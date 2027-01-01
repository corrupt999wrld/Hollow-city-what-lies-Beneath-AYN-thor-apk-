#!/usr/bin/env python3
"""Turn a love-android 11.5a checkout into The Hollow City for the AYN Thor.

usage: patch_android.py love_android_dir repo_dir game.love build_number
Every edit must match exactly once, so a changed engine stops the build.
"""
import os
import re
import shutil
import sys

engine, repo, love, number = sys.argv[1:5]


def edit(path, pattern, new):
    full = os.path.join(engine, path)
    text = open(full, encoding="utf-8").read()
    text, count = re.subn(pattern, lambda m: new, text, flags=re.M)
    if count != 1:
        sys.exit("%s: expected one match for %r, found %d" % (path, pattern, count))
    open(full, "w", encoding="utf-8").write(text)


edit("gradle.properties", r"^app\.name_byte_array=.*$", "app.name=The Hollow City")
edit("gradle.properties", r"^app\.application_id=.*$", "app.application_id=com.corrupt999wrld.hollowcity")
edit("gradle.properties", r"^app\.orientation=.*$", "app.orientation=sensorLandscape")
edit("gradle.properties", r"^app\.version_code=.*$", "app.version_code=%d" % int(number))
edit("gradle.properties", r"^app\.version_name=.*$", "app.version_name=1.%d" % int(number))

edit("app/src/main/AndroidManifest.xml", r'android:name="org\.love2d\.android\.GameActivity"',
     'android:name="com.corrupt999wrld.hollowcity.HollowActivity"')
# Android restarts an app on any change it was not told the app can take. Dark
# mode switching or plugging into a TV must not throw away an unsaved game
edit("app/src/main/AndroidManifest.xml",
     r'android:configChanges="orientation\|screenSize\|smallestScreenSize\|screenLayout\|keyboard\|keyboardHidden\|navigation"',
     'android:configChanges="orientation|screenSize|smallestScreenSize|screenLayout|keyboard|keyboardHidden|navigation'
     '|uiMode|density|fontScale|locale|layoutDirection|touchscreen|colorMode|mcc|mnc"')
# the game never listens, so it should not ask for the microphone
edit("app/src/main/AndroidManifest.xml", r'^[ \t]*<uses-permission android:name="android\.permission\.RECORD_AUDIO" />\n', "")
# the Thor is 64-bit: one engine build keeps the app small
edit("love/build.gradle", r"abiFilters 'armeabi-v7a', 'arm64-v8a'", "abiFilters 'arm64-v8a'")
# code shrinking off in both modules, so nothing the engine or our screen needs is stripped
edit("app/build.gradle", r"minifyEnabled true", "minifyEnabled false")
edit("love/build.gradle", r"minifyEnabled true", "minifyEnabled false")

java = "app/src/main/java/com/corrupt999wrld/hollowcity"
shutil.copytree(os.path.join(repo, "android/java/com/corrupt999wrld/hollowcity"),
                os.path.join(engine, java))

icons = os.path.join(repo, "android/icons")
for folder in os.listdir(icons):
    target = os.path.join(engine, "app/src/main/res", folder, "love.png")
    if not os.path.exists(target):
        sys.exit("no engine icon to replace at " + target)
    shutil.copy(os.path.join(icons, folder, "love.png"), target)

assets = os.path.join(engine, "app/src/embed/assets")
os.makedirs(assets, exist_ok=True)
shutil.copy(love, os.path.join(assets, "game.love"))
print("patched for The Hollow City, build", number)
