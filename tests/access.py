"""Offline tests for the per-account access package. No installation, USB, GUI or pkexec."""
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'src'
PACK=ROOT/'packaging'
UID=os.getuid()
USER=pwd.getpwuid(UID).pw_name
spec=importlib.util.spec_from_file_location('lighting_access',APP/'access.py')
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class Access(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not UID or UID!=os.geteuid():
            raise RuntimeError('Run only as an unprivileged local account')
        cls.tmp=Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.deb=cls.tmp/'access.deb'
        cls.env=dict(PATH='/usr/bin:/bin',HOME=str(cls.tmp),TMPDIR=str(cls.tmp),LANG='C.UTF-8')
        subprocess.run(['/usr/bin/python3','-I','-B',PACK/'build_access.py',cls.deb],
                       check=True,cwd=cls.tmp,env=cls.env,stdout=subprocess.PIPE)

    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.tmp)))
        subprocess.run(['/usr/bin/dpkg-deb','--raw-extract',self.deb,self.root],
                       check=True,env=self.env,cwd=self.tmp)
        self.folder=self.root/a.ROOT.relative_to('/')
        self.policy=self.root/a.POLICY.relative_to('/')
        self.rule=self.root/a.RULE.relative_to('/')
        self.exe=self.folder/'open-lights'

    def test_payload_and_dependencies(self):
        info=(self.root/'DEBIAN/control').read_text()
        self.assertIn('Package: local-rog-lighting-access\n',info)
        self.assertIn('Architecture: amd64\n',info)
        dependencies=set(re.search(r'(?m)^Depends: (.*)$',info)[1].split(', '))
        expected={'libc6','python3','pkexec','polkitd','python3-pil','fonts-noto-cjk','fonts-dejavu-core'}
        self.assertTrue(expected<=dependencies)
        notices={'LICENSE','COPYRIGHT.md','REUSE.toml','MPL-2.0.txt','THIRD_PARTY.md'}
        self.assertEqual({p for p in self.root.rglob('*') if p.is_file()},
                         {self.rule,self.policy,self.exe,self.folder/'installed.json',
                          self.root/'DEBIAN/control',self.root/'DEBIAN/preinst',
                          *(self.folder/name for name in set(a.PAYLOAD)|notices)})
        listing=subprocess.check_output(['/usr/bin/dpkg-deb','--contents',self.deb],text=True,env=self.env)
        for line in listing.splitlines():
            mode,owner=line.split()[:2]
            self.assertEqual(owner,'root/root')
            self.assertIn(mode,('drwxr-xr-x','-rwxr-xr-x','-rw-r--r--'))
        for name in set(a.PAYLOAD)|notices:
            source = APP
            if name in {'LICENSE', 'REUSE.toml'}:
                source = ROOT
            elif name in {'COPYRIGHT.md', 'THIRD_PARTY.md'}:
                source = ROOT/'docs'
            self.assertEqual((self.folder/name).read_bytes(), (source/name).read_bytes())
        self.assertEqual(json.loads((self.folder/'installed.json').read_bytes()),
                         dict(uid=UID,abi=1,digest=a.digest(APP)))

    def test_action_scope(self):
        actions=ET.parse(self.policy).getroot().findall('action')
        self.assertEqual([x.attrib['id'] for x in actions],[a.ACTION])
        self.assertEqual({child.tag:child.text for child in actions[0].find('defaults')},
                         {'allow_active':'no','allow_inactive':'no','allow_any':'no'})
        self.assertEqual({x.attrib['key']:x.text for x in actions[0].findall('annotate')},
                         {'org.freedesktop.policykit.exec.path':str(a.ROOT/'open-lights')})
        script="""
          const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
          const [file,account,program,id]=process.argv.slice(1);
          const rules=[];
          vm.runInNewContext(fs.readFileSync(file,'utf8'),{
            polkit:{addRule:f=>rules.push(f),Result:{YES:'yes',NO:'no'}}
          });
          assert.equal(rules.length,1);
          for(const user of [account,'not-the-owner','root'])
          for(const active of [true,false])
          for(const local of [true,false])
          for(const path of [program,program+'-other','/usr/bin/python3',undefined])
          for(const runAs of ['root',account,undefined])
          for(const key of [id,'org.freedesktop.policykit.exec',id+'.extra']){
            const details={program:path,user:runAs};
            const r=rules[0]({id:key,lookup:k=>details[k]}, {user,active,local});
            const valid=user===account&&active&&local&&path===program&&runAs==='root';
            assert.equal(r,key!==id?undefined:(valid?'yes':'no'));
          }
        """
        subprocess.run([shutil.which('node'),'-e',script,self.rule,USER,a.ROOT/'open-lights',a.ACTION],
                       cwd=self.tmp,env=self.env,check=True)

    def test_packaged_driver_contract(self):
        # Only import the extracted modules. All open operations are replaced.
        module=importlib.util.spec_from_file_location('packaged_session',self.folder/'session.py')
        session=importlib.util.module_from_spec(module)
        module.loader.exec_module(session)
        driver=session.b._driver()
        self.assertEqual({p:v[1] for p,v in driver.DEVICES.items()}, {'19b6':64,'193b':640})
        with patch.object(driver,'open_device',side_effect=[51,52]) as opened, \
             patch.object(session.b,'_open_brightness',return_value=53):
            self.assertEqual(session.open_nodes(driver),{'19b6':51,'193b':52,'led':53})
            self.assertEqual([item.args for item in opened.call_args_list],[('19b6',),('193b',)])
        (self.folder/'rog-lights.py').write_text('# changed')
        with self.assertRaises(RuntimeError):
            session.b._driver()

    def test_launcher(self):
        self.assertEqual(stat.S_IMODE(self.exe.stat().st_mode),0o755)
        self.assertTrue(self.exe.read_bytes().startswith(b'\x7fELF'))
        for args in ([],['--help'],['/usr/bin/python3','-c','pass']):
            for uid in ('0',str(UID),str(UID+1)):
                result=subprocess.run([self.exe,*args],env={**self.env,'PKEXEC_UID':uid},cwd=self.tmp,
                                      input=b'',capture_output=True,timeout=3)
                self.assertEqual(result.returncode,64)
        # A second, test-only binary simulates the identity query and captures
        # execve rather than launching the real device session. No uid changes.
        harness=r"""
#include <unistd.h>
#include <string.h>
uid_t __wrap_geteuid(void) {return 0;}
static int same(char *const a[],const char *const b[]) {
   unsigned i=0;
   for(;b[i];++i)if(!a[i]||strcmp(a[i],b[i]))return 0;
   return a[i]==NULL;
}
int __wrap_execve(const char *file,char *const argv[],char *const envp[]) {
   const char *args[]={"/usr/bin/python3","-I","-B","-S",
                      "/usr/lib/rog-lighting-access/session.py",NULL};
   const char *env[]={"PKEXEC_UID=" DESKTOP_UID,"PATH=/usr/bin:/bin","LANG=C.UTF-8",NULL};
   _exit(!strcmp(file,args[0])&&same(argv,args)&&same(envp,env)?0:89);
}
"""
        stub=self.root/'mock-wrapper'
        subprocess.run(['/usr/bin/gcc','-std=gnu17',f'-DDESKTOP_UID="{UID}"',
                        '-Wl,--wrap=geteuid,--wrap=execve',PACK/'open-lights.c','-x','c','-','-o',stub],
                       input=harness,text=True,env=self.env,cwd=self.tmp,check=True)
        def check(code,uid,*args,regular=False):
            env={**self.env,'PYTHONPATH':'ignore','SUDO_UID':str(UID)}
            if uid is not None:env['PKEXEC_UID']=str(uid)
            result=subprocess.run([stub,*args],env=env,cwd=self.tmp,timeout=3,
                                  stdin=subprocess.DEVNULL if regular else subprocess.PIPE,
                                  capture_output=True)
            self.assertEqual(result.returncode,code)
        for wrong in (None,0,UID+1,'-'+str(UID),str(UID)+'x'):
            check(64,wrong)
        check(64,UID,'extra')
        check(65,UID,regular=True)
        check(0,UID)

    def test_preinstall_guards(self):
        original=(self.root/'DEBIAN/preinst').read_text()
        self.assertNotIn('@UID@',original)
        self.assertNotIn('@ACCOUNT@',original)
        # Leave the hook's system tool PATH intact. All tested install paths
        # redirect into the private extraction folder, owned by this test uid.
        header,body=original.split('case "$1"',1)
        data=header+'case "$1"'+body.replace('/usr','"$scope"/usr')
        data=data.replace('-uid 0',f'-uid {UID}')
        def hook(action,ok,source=data):
            reply=subprocess.run(['/bin/sh','-s','--',action],text=True,input=source,
                                 cwd=self.tmp,env={**self.env,'scope':str(self.root)},capture_output=True)
            self.assertEqual(reply.returncode==0,ok,reply.stderr)
        hook('upgrade',True)
        hook('install',False)
        hook('upgrade',False,data.replace('id -u '+USER,'printf 0'))
        self.rule.chmod(0o666)
        hook('upgrade',False)
        self.rule.chmod(0o644)
        (self.folder/'unknown-link').symlink_to('session.py')
        hook('upgrade',False)
        shutil.rmtree(self.folder)
        self.rule.unlink()
        self.policy.unlink()
        hook('install',True)
        self.rule.symlink_to('missing')
        hook('install',False)
        self.rule.unlink()
        self.policy.parent.chmod(0o777)
        hook('install',False)

    def test_selection_and_compatibility(self):
        prefix=['/usr/bin/pkexec','--disable-internal-agent']
        with patch.object(a,'legacy_available',return_value=True):
            self.assertEqual(a.command(True),[*prefix,'/usr/lib/rog-lighting-access/open-lights'])
        with patch.object(a,'legacy_available',return_value=False):
            with self.assertRaises(RuntimeError):a.command(True)
        self.assertEqual(a.command(False),[*prefix,'/usr/bin/python3','-I','-B','-S',str(APP/'session.py')])
        self.enterContext(patch.multiple(a,ROOT=self.folder,RULE=self.rule,POLICY=self.policy))
        self.assertFalse(a.available()) # Real extracted files are owned by this account.
        lstat=Path.lstat
        def pretend_root(path):
            if path in self.root.parents:
                path=self.root
            st=list(lstat(path))
            st[stat.ST_UID]=0
            return os.stat_result(st)
        self.enterContext(patch.object(Path,'lstat',pretend_root))
        self.assertTrue(a.available())
        meta=self.folder/'installed.json'
        record=json.loads(meta.read_text())
        for bad in [[],{},dict(record,uid=UID+1),dict(record,abi=2),dict(record,digest='old')]:
            meta.write_text(json.dumps(bad))
            self.assertFalse(a.available())
        meta.write_text(json.dumps(record))
        self.assertTrue(a.available())
        new,old=a.digest(APP),'f4e279c2cc69034674bf2cf7b7b117296ce6870501513976b1a7a66350c99cc5'
        meta.write_text(json.dumps(dict(record,digest=old)))
        for pair,allowed in [((new,old),False),(('unknown',old),False),((new,'unknown'),False)]:
            with patch.object(a,'digest',side_effect=pair):
                self.assertEqual(a.available(),allowed)
        meta.write_text(json.dumps(record))
        for item in (self.exe,self.rule,self.policy,meta,self.folder/'session.py',self.folder):
            mode=stat.S_IMODE(item.stat().st_mode)
            item.chmod(mode|0o022)
            self.assertFalse(a.available())
            item.chmod(mode)
        self.exe.chmod(0o644)
        self.assertFalse(a.available())
        self.exe.chmod(0o755)
        self.assertTrue(a.available())
        file=self.folder/'effects.py'
        file.write_text('# changed')
        self.assertFalse(a.available())
        file.unlink()
        copy=self.tmp/'same-data'
        shutil.copyfile(APP/'effects.py',copy)
        file.symlink_to(copy)
        self.assertFalse(a.available())
        file.unlink()
        self.assertFalse(a.available())


if __name__=='__main__':
    unittest.main(verbosity=2)
