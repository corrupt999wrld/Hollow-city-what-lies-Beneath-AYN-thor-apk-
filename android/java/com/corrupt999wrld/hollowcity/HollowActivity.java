package com.corrupt999wrld.hollowcity;

import android.os.Bundle;

import org.love2d.android.GameActivity;

/** The game engine's own activity, plus the Thor's lower screen. */
public class HollowActivity extends GameActivity {
    private SecondScreen second;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (mBrokenLibraries) return;
        second = new SecondScreen(this);
        second.start();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (second != null) second.show();
    }

    @Override
    public void onResume() {
        super.onResume();
        if (second != null) second.show(); // does nothing if it is already up
    }

    @Override
    protected void onStop() {
        if (second != null) second.hide();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        if (second != null) {
            second.close();
            second = null;
        }
        super.onDestroy();
    }

    /** The Back button must not drop you out of the game. */
    @Override
    public void onBackPressed() {
    }
}
