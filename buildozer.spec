[app]
title = Кот Мурзик
package.name = murzik
package.domain = org.murzik
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 0.1
requirements = python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0,requests,urllib3,certifi,idna,charset-normalizer,pyjnius
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,QUERY_ALL_PACKAGES,CAMERA
android.api = 33
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
