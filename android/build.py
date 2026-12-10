"""Build and sign the dependency-free Android client with official SDK Build Tools.

No Gradle installation is needed. Keep --signing-dir private and retain it for updates.
"""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
parser = argparse.ArgumentParser()
parser.add_argument('--jdk', required=True, type=Path)
parser.add_argument('--tools', required=True, type=Path)
parser.add_argument('--android-jar', required=True, type=Path)
parser.add_argument('--work', required=True, type=Path)
parser.add_argument('--signing-dir', required=True, type=Path)
parser.add_argument('--output', required=True, type=Path)
args = parser.parse_args()
stage = args.work.resolve()
stage.mkdir(parents=True, exist_ok=True)
for name in ('classes','generated','dex','test-classes'):
    (stage/name).mkdir(exist_ok=True)
java = args.jdk.resolve()/'bin/java.exe'
javac = args.jdk.resolve()/'bin/javac.exe'
tools = args.tools.resolve()
android = args.android_jar.resolve()
creation = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
def run(*cmd):
    environment = dict(os.environ)
    if str(cmd[0]).lower().endswith(('java.exe', 'javac.exe', 'keytool.exe')):
        environment['JAVA_TOOL_OPTIONS'] = '-Dfile.encoding=UTF-8 -Duser.language=en -Duser.country=US'
    result = subprocess.run([str(x) for x in cmd], capture_output=True, text=True,
                            encoding='utf-8', errors='replace', creationflags=creation, env=environment)
    if result.stdout:
        print(result.stdout, flush=True)
    if result.stderr:
        print(result.stderr, flush=True)
    result.check_returncode()

print('Compile resources and manifest', flush=True)
run(tools/'aapt2.exe','compile','--dir',HERE/'res','-o',stage/'resources.zip')
run(tools/'aapt2.exe','link','-o',stage/'base.apk','-I',android,
    '--manifest',HERE/'AndroidManifest.xml','--java',stage/'generated',
    '--version-code','1','--version-name','1.0',stage/'resources.zip')
sources = list((HERE/'src').rglob('*.java')) + list((stage/'generated').rglob('*.java'))
print('Compile Java and test address validation', flush=True)
bootclasspath = str(android) + os.pathsep + str(tools/'core-lambda-stubs.jar')
run(javac,'-encoding','UTF-8','-source','8','-target','8','-bootclasspath',bootclasspath,
    '-d',stage/'classes',*sources)
run(javac,'-encoding','UTF-8','-d',stage/'test-classes',
    HERE/'src/local/deskpanel/app/Connection.java', HERE/'tests/ConnectionTest.java')
run(java,'-cp',stage/'test-classes','ConnectionTest')
with zipfile.ZipFile(stage/'classes.jar','w') as archive:
    for path in (stage/'classes').rglob('*.class'):
        archive.write(path,path.relative_to(stage/'classes'))
print('Convert to Android DEX', flush=True)
run(java,'-cp',tools/'lib/d8.jar','com.android.tools.r8.D8','--release','--min-api','26',
    '--lib',android,'--output',stage/'dex',stage/'classes.jar')
shutil.copyfile(stage/'base.apk',stage/'unsigned.apk')
with zipfile.ZipFile(stage/'unsigned.apk','a',zipfile.ZIP_DEFLATED) as archive:
    for path in (stage/'dex').glob('*.dex'):
        archive.write(path,path.name)
run(tools/'zipalign.exe','-f','-p','4',stage/'unsigned.apk',stage/'aligned.apk')

signing = args.signing_dir.resolve()
signing.mkdir(parents=True,exist_ok=True)
keystore = signing/'deskpanel.p12'
password = signing/'password.txt'
if not keystore.exists():
    if not password.exists():
        password.write_text(secrets.token_urlsafe(36), encoding='utf-8')
    run(args.jdk/'bin/keytool.exe','-genkeypair','-keystore',keystore,'-storetype','PKCS12',
        '-storepass:file',password,'-alias','deskpanel','-keyalg','RSA','-keysize','3072',
        '-validity','10000','-dname','CN=DeskPanel Local','-noprompt')
if not password.exists():
    raise SystemExit('Signing password file is missing; retain the original signing directory.')
args.output.parent.mkdir(parents=True,exist_ok=True)
print('Sign and verify APK',flush=True)
run(java,'-jar',tools/'lib/apksigner.jar','sign','--ks',keystore,'--ks-key-alias','deskpanel',
    '--ks-pass','file:'+str(password),
    '--v1-signing-enabled','true','--v2-signing-enabled','true','--v3-signing-enabled','true',
    '--v4-signing-enabled','false',
    '--out',args.output.resolve(),stage/'aligned.apk')
run(java,'-jar',tools/'lib/apksigner.jar','verify','--verbose','--print-certs',args.output.resolve())
run(tools/'aapt2.exe','dump','badging',args.output.resolve())
digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
args.output.with_suffix('.apk.sha256').write_text(digest+'  '+args.output.name+'\n')
print('APK:',args.output.resolve(),flush=True)
print('SHA256:',digest,flush=True)
