#!/usr/bin/env python3
"""check_jni.py <apk> [--dexdump PATH] [--nm PATH]: every `native` method of dev.nxnative.android.* and dev.peanuts.* in the APK's DEX must have its JNI symbol
(Java_<class>_<method>, or the overloaded form Java_<class>_<method>__<args>) exported by one of the APK's arm64-v8a .so files. Prints each one missing and exits 1
when any is; 0 otherwise. The Native class is one for every host, and a game process loads one host's pair only, so its methods must be in EACH pair (libnxhost_X.so +
libnxlaunch_X.so): one missing from a single host ends every game of that host when it is called. check_jni.py --source: the same for Native.java against both
nxlaunch.c, without a build. Tools: dexdump (Android build-tools) and llvm-nm / nm (the NDK's), found on PATH or given. (EVOLVED: 274 §2)"""
import argparse, os, re, shutil, subprocess, sys, tempfile, zipfile

def find(name, given):
    if given: return given
    for n in (name, name + '.exe', name + '.bat'):
        p = shutil.which(n)
        if p: return p
    sys.exit(f'{name} not found: give --{name.replace("llvm-", "")} or put it on PATH')

def mangle(s):
    out = []
    for ch in s:
        if ch == '.' or ch == '/': out.append('_')
        elif ch == '_': out.append('_1')
        elif ch == ';': out.append('_2')
        elif ch == '[': out.append('_3')
        elif ch.isalnum() and ord(ch) < 128: out.append(ch)
        else: out.append('_0%04x' % ord(ch))
    return ''.join(out)

HOST_CLASS = 'dev/nxnative/android/Native'   # the class whose natives every host's pair must have

def source():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); bad = 0
    def read(p): return re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', open(os.path.join(root, p), encoding='utf-8').read(), flags=re.S))
    names = sorted(set(re.findall(r'\bnative\s+[\w.\[\]]+\s+(\w+)\s*\(', read('android/app/src/main/java/dev/nxnative/android/Native.java'))))
    for c in ('android/app/src/main/cpp/nxlaunch.c', 's1/android/app/src/main/cpp/nxlaunch.c'):
        have = set(re.findall(r'Java_dev_nxnative_android_Native_(\w+?)(?:__\w*)?\s*\(', read(c)))
        miss = [n for n in names if n not in have]; bad += len(miss)
        print(f'check_jni: {c}: {len(names) - len(miss)} of {len(names)} native methods' + ''.join(f'\nMISSING {n}' for n in miss))
    if not names: print('check_jni: no native methods found'); return 1
    return 1 if bad else 0

def main():
    if sys.argv[1:] == ['--source']: return source()
    ap = argparse.ArgumentParser(); ap.add_argument('apk'); ap.add_argument('--dexdump'); ap.add_argument('--nm'); a = ap.parse_args()
    dexdump = find('dexdump', a.dexdump); nm = a.nm or shutil.which('llvm-nm') or shutil.which('llvm-nm.exe') or find('nm', None)
    with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(a.apk) as z:
        dexes = [n for n in z.namelist() if re.fullmatch(r'classes\d*\.dex', n)]
        libs = [n for n in z.namelist() if n.startswith('lib/arm64-v8a/') and n.endswith('.so')]
        for n in dexes + libs: z.extract(n, t)
        natives = set()
        for d in dexes:
            out = subprocess.run([dexdump, os.path.join(t, d)], capture_output=True, text=True, errors='replace').stdout
            cls = None; name = None
            for line in out.splitlines():
                m = re.match(r"\s*Class descriptor\s*:\s*'L([^;]+);'", line)
                if m: cls = m.group(1); continue
                m = re.match(r"\s*name\s*:\s*'([^']+)'", line)
                if m: name = m.group(1); continue
                if 'NATIVE' in line and line.strip().startswith('access') and cls and name and (cls.startswith('dev/nxnative/android/') or cls.startswith('dev/peanuts/')):
                    natives.add((cls, name))
        syms = set(); by_lib = {}
        for l in libs:
            out = subprocess.run([nm, '-D', '--defined-only', os.path.join(t, l)], capture_output=True, text=True, errors='replace').stdout
            for line in out.splitlines():
                f = line.split()
                if f and f[-1].startswith('Java_'): syms.add(f[-1]); by_lib.setdefault(os.path.basename(l), set()).add(f[-1])
    missing = []
    for cls, name in sorted(natives):
        base = 'Java_' + mangle(cls) + '_' + mangle(name)
        if base not in syms and not any(s.startswith(base + '__') for s in syms): missing.append(f'{cls.replace("/", ".")}.{name} ({base})')
    for lib in sorted(os.path.basename(x) for x in libs):   # each host's pair on its own
        if not lib.startswith('libnxlaunch'): continue
        have = by_lib.get(lib, set()) | by_lib.get(lib.replace('libnxlaunch', 'libnxhost'), set())
        for cls, name in sorted(natives):
            base = 'Java_' + mangle(cls) + '_' + mangle(name)
            if cls == HOST_CLASS and base in syms and base not in have: missing.append(f'{cls.replace("/", ".")}.{name} in {lib}')
    print(f'check_jni: {len(natives)} native methods in the DEX, {len(syms)} JNI symbols in {len(libs)} libraries')
    for m in missing: print('MISSING', m)
    print('check_jni: OK' if not missing else f'check_jni: {len(missing)} missing')
    return 1 if missing else 0

if __name__ == '__main__':
    sys.exit(main())
