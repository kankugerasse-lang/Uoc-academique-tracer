[app]
title = UOC Academic Tracker
package.name = uoctracker
package.domain = cd.uoc.kananga
source.dir = .
source.include_exts = py
version = 0.2.0
requirements = python3,kivy==2.3.0,sqlite3,openssl
orientation = portrait
fullscreen = 0
android.permissions = WRITE_EXTERNAL_STORAGE, READ_EXTERNAL_STORAGE
android.api = 33
android.build_tools_version = 34.0.0
android.minapi = 21
android.archs = arm64-v8a
android.ndk = 25b
p4a.branch = v2024.01.21



android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
