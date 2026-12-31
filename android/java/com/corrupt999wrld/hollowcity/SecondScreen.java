package com.corrupt999wrld.hollowcity;

import android.app.Activity;
import android.app.Presentation;
import android.content.Context;
import android.content.DialogInterface;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Display;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.Charset;
import java.util.concurrent.LinkedBlockingQueue;

/**
 * Owns the Thor's lower screen. The game (Lua) connects over a socket that only
 * this device can reach: it sends finished lower-screen pictures, and gets back
 * whether there is a second screen and where it was touched.
 */
final class SecondScreen implements DisplayManager.DisplayListener {
    private static final int PORT = 47613;
    private static final int WIDE = 320, HIGH = 240; // the 3DS lower screen
    private static final String TAG = "HollowCity";
    private static final Charset ASCII = Charset.forName("US-ASCII");

    private final Activity activity;
    private final DisplayManager displays;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final LinkedBlockingQueue<String> outbox = new LinkedBlockingQueue<String>(64);
    private final Object drawing = new Object();
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);

    private Panel panel;
    private Bitmap picture;          // guarded by "drawing"
    private SurfaceHolder surface;   // guarded by "drawing"
    private ServerSocket server;
    private Thread writer;
    private volatile Socket client;
    private volatile boolean closed, visible;
    private boolean wanted; // the app is on screen (UI thread only)

    SecondScreen(Activity activity) {
        this.activity = activity;
        this.displays = (DisplayManager) activity.getSystemService(Context.DISPLAY_SERVICE);
    }

    void start() {
        displays.registerDisplayListener(this, ui);
        new Thread(new Runnable() {
            public void run() { serve(); }
        }, "lower-screen-in").start();
        writer = new Thread(new Runnable() {
            public void run() { write(); }
        }, "lower-screen-out");
        writer.start();
    }

    // ---- showing the second screen (all on the UI thread) ----

    @SuppressWarnings("deprecation")
    private Display other() {
        int mine = activity.getWindowManager().getDefaultDisplay().getDisplayId();
        for (Display d : displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION)) {
            if (d.getDisplayId() != mine) return d;
        }
        for (Display d : displays.getDisplays()) {
            if (d.getDisplayId() != mine && (d.getFlags() & Display.FLAG_PRIVATE) == 0) return d;
        }
        return null;
    }

    void show() {
        wanted = true;
        if (closed || panel != null) return;
        Display d = other();
        if (d == null) {
            setVisible(false);
            return;
        }
        try {
            final Panel made = new Panel(activity, d);
            made.setOnDismissListener(new DialogInterface.OnDismissListener() {
                public void onDismiss(DialogInterface dialog) {
                    lost(made);
                }
            });
            panel = made;
            made.show();
            setVisible(true);
        } catch (RuntimeException e) { // the screen went away, or refused us
            Log.w(TAG, "no second screen", e);
            panel = null;
            setVisible(false);
        }
    }

    void hide() {
        wanted = false;
        drop();
    }

    private void drop() {
        Panel old = panel;
        panel = null; // first, so that closing it on purpose does not reopen it
        if (old != null) {
            try {
                old.dismiss();
            } catch (RuntimeException e) {
                Log.w(TAG, "closing second screen", e);
            }
        }
        setVisible(false);
    }

    /** Android closes the window by itself if that screen changes: open it again. */
    private void lost(Panel which) {
        if (panel != which) return;
        panel = null;
        setVisible(false);
        ui.postDelayed(new Runnable() {
            public void run() {
                if (wanted) show();
            }
        }, 400);
    }

    private void setVisible(boolean value) {
        visible = value;
        say(value ? "S 1" : "S 0");
    }

    public void onDisplayAdded(int id) {
        if (wanted) show();
    }

    public void onDisplayChanged(int id) {
        if (wanted && panel == null) show();
    }

    public void onDisplayRemoved(int id) {
        if (panel != null && panel.getDisplay().getDisplayId() == id) {
            drop();
            if (wanted) show();
        }
    }

    void close() {
        closed = true;
        displays.unregisterDisplayListener(this);
        hide();
        if (writer != null) writer.interrupt();
        try {
            if (server != null) server.close();
            Socket c = client;
            if (c != null) c.close();
        } catch (IOException e) {
            Log.w(TAG, "closing link", e);
        }
    }

    // ---- the link to the game ----

    private void say(String line) {
        if (client != null) outbox.offer(line);
    }

    private void write() {
        while (!closed) {
            try {
                String line = outbox.take();
                Socket c = client;
                if (c != null) c.getOutputStream().write((line + "\n").getBytes(ASCII));
            } catch (InterruptedException e) {
                return;
            } catch (IOException e) {
                Log.w(TAG, "link write", e);
            }
        }
    }

    private void serve() {
        try {
            server = new ServerSocket();
            server.setReuseAddress(true);
            server.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), PORT));
        } catch (IOException e) {
            Log.e(TAG, "cannot open the link", e);
            return;
        }
        while (!closed) {
            try {
                Socket s = server.accept();
                s.setTcpNoDelay(true);
                outbox.clear();
                client = s;
                say(visible ? "S 1" : "S 0");
                receive(s);
                client = null;
                s.close();
            } catch (IOException e) {
                client = null;
                if (!closed) Log.w(TAG, "link lost", e);
            }
        }
    }

    /** "F width height row rows\n", then those rows of the picture as RGBA pixels. */
    private void receive(Socket s) throws IOException {
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 16));
        byte[] pixels = null;
        StringBuilder head = new StringBuilder();
        while (!closed) {
            head.setLength(0);
            int ch;
            while ((ch = in.read()) != '\n') {
                if (ch < 0 || head.length() > 40) return;
                head.append((char) ch);
            }
            String[] p = head.toString().split(" ");
            if (p.length != 5 || !p[0].equals("F")) return;
            int w = Integer.parseInt(p[1]), h = Integer.parseInt(p[2]);
            int top = Integer.parseInt(p[3]), rows = Integer.parseInt(p[4]);
            if (w <= 0 || h <= 0 || w > 2048 || h > 2048 || top < 0 || rows <= 0 || rows > h - top) return;
            int n = w * h * 4;
            if (pixels == null || pixels.length != n) pixels = new byte[n]; // the whole picture, patched
            in.readFully(pixels, top * w * 4, rows * w * 4);
            synchronized (drawing) {
                if (picture == null || picture.getWidth() != w || picture.getHeight() != h) {
                    picture = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
                }
                picture.copyPixelsFromBuffer(ByteBuffer.wrap(pixels));
                paintNow();
            }
        }
    }

    /** Puts the latest picture on the panel, centred, keeping its 4:3 shape. */
    private void paintNow() {
        synchronized (drawing) {
            if (surface == null) return;
            Canvas c = null;
            try {
                c = Build.VERSION.SDK_INT >= 26 ? surface.lockHardwareCanvas() : surface.lockCanvas();
                if (c == null) return;
                c.drawColor(Color.BLACK);
                if (picture != null) c.drawBitmap(picture, null, fit(c.getWidth(), c.getHeight()), paint);
            } catch (RuntimeException e) {
                Log.w(TAG, "drawing", e);
            } finally {
                if (c != null) surface.unlockCanvasAndPost(c);
            }
        }
    }

    private static RectF fit(int width, int height) {
        float s = Math.min(width / (float) WIDE, height / (float) HIGH);
        float x = (width - WIDE * s) / 2, y = (height - HIGH * s) / 2;
        return new RectF(x, y, x + WIDE * s, y + HIGH * s);
    }

    // ---- the window on the second screen ----

    private final class Panel extends Presentation {
        Panel(Context context, Display display) {
            super(context, display);
        }

        @Override
        @SuppressWarnings("deprecation")
        protected void onCreate(Bundle savedInstanceState) {
            super.onCreate(savedInstanceState);
            Window window = getWindow();
            // never take the focus, or the buttons would stop reaching the game
            window.addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                    | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                    | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                    | WindowManager.LayoutParams.FLAG_FULLSCREEN);
            setContentView(new Screen(getContext()));
            window.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_FULLSCREEN);
        }
    }

    private final class Screen extends SurfaceView implements SurfaceHolder.Callback {
        Screen(Context context) {
            super(context);
            getHolder().addCallback(this);
        }

        public void surfaceCreated(SurfaceHolder holder) {
            synchronized (drawing) {
                surface = holder;
            }
        }

        public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
            paintNow();
        }

        public void surfaceDestroyed(SurfaceHolder holder) {
            synchronized (drawing) {
                if (surface == holder) surface = null;
            }
        }

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
                int i = e.getActionIndex();
                RectF area = fit(getWidth(), getHeight());
                if (area.contains(e.getX(i), e.getY(i))) {
                    int x = (int) ((e.getX(i) - area.left) * WIDE / area.width());
                    int y = (int) ((e.getY(i) - area.top) * HIGH / area.height());
                    say("D " + x + " " + y);
                }
            }
            return true;
        }
    }
}
