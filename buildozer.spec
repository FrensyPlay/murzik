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
android.permissions = INTERNET,QUERY_ALL_PACKAGES,com.android.alarm.permission.SET_ALARM
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
# Стабильная версия python-for-android с Python 3.11 (master сейчас на 3.14 и ломает сборку)
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
