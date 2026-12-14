#!/usr/bin/env python3
"""Write a stand-in for the AAPlugin 1.1.2 USB release zip (dummy files, same layout).

usage: fake_release_zip.py OUT.zip
"""
import sys
import zipfile

AAP = ['AAPlugin.manifest', 'AAPlugin.so', 'AAPlugin.xml', 'aapsplash', 'cicaalive', 'dspload',
       'libcicaa.so']

with zipfile.ZipFile(sys.argv[1], 'w') as z:
    for n in AAP:
        z.writestr('AAP/' + n, 'base ' + n)
    z.writestr('copie_scr.sh', 'old installer')
    z.writestr('AAPLUGIN-INSTALL.txt', 'AAPlugin 1.1.2 - test base\r\n')
