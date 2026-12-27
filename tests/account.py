"""Unprivileged, offline tests. No pkexec, installed policies or real device sessions."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

PACK = Path(__file__).resolve().parents[1] / 'packaging'
MODES = ('account', 'automatic', 'forget', 'cleanup')
PREFIX = '49-local.rog.lighting.account-'
USERS = 'alex-x.2:x:1101:1101::/:/bin/false\nother_2:x:1102:1102::/:/bin/false\n'

# The linker redirects the root directory, passwd database, ownership checks
# and session execution in these test binaries only. Never change real UIDs.
STUB = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <pwd.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <unistd.h>
uid_t __wrap_geteuid(void) { return 0; }
int __real_fstat(int, struct stat *);
int __wrap_fstat(int fd, struct stat *st) {
    int rc=__real_fstat(fd,st);
    if (rc==0 && st->st_uid==getuid())
        st->st_gid=st->st_uid=0;
    return rc;
}
int __wrap_fchown(int fd, uid_t uid, gid_t gid) {
    assert(fd>=0 && !uid && !gid);
    return 0;
}
int __real_openat(int, const char *, int, ...);
int __wrap_openat(int dir,const char *file,int flags,...) {
    mode_t bits=0;
    if (flags & O_CREAT) {
        va_list args;
        va_start(args,flags);
        bits=va_arg(args,int);
        va_end(args);
    }
    assert(flags & O_NOFOLLOW);
    if (dir==AT_FDCWD) {
        assert(!strcmp(file,"/") && getuid()!=0 && getenv("TEST_ROOT"));
        file=getenv("TEST_ROOT");
    } else {
        assert(!strchr(file,'/') && strcmp(file,".."));
    }
    return __real_openat(dir,file,flags,bits);
}
FILE *__real_fopen(const char *,const char *);
FILE *__wrap_fopen(const char *path,const char *mode) {
    assert(!strcmp(path,"/etc/passwd") && mode[0]=='r');
    return __real_fopen(getenv("TEST_PASSWD"),mode);
}
static struct passwd users[] = {
    {.pw_uid=1101,.pw_gid=1101,.pw_name="alex-x.2"},
    {.pw_uid=1102,.pw_gid=1102,.pw_name="other_2"},
    {.pw_uid=1103,.pw_gid=1103,.pw_name="bad\"name"}
};
struct passwd *__wrap_getpwuid(uid_t id) {
    for (int i=0;i<3;++i) if (users[i].pw_uid==id) return users+i;
    return NULL;
}
struct passwd *__wrap_getpwnam(const char *name) {
    for (int i=0;i<3;++i) if (!strcmp(users[i].pw_name,name)) return users+i;
    return NULL;
}
int __wrap_execve(const char *path,char *const argv[],char *const envp[]) {
    char id[64];
    snprintf(id,sizeof(id),"PKEXEC_UID=%s",getenv("PKEXEC_UID"));
    assert(!strcmp(path,"/usr/bin/python3") && !strcmp(argv[0],path));
    assert(!strcmp(argv[1],"-I") && !strcmp(argv[2],"-B") && !strcmp(argv[3],"-S"));
    assert(!strcmp(argv[4],"/opt/rog-lighting/session.py") && !argv[5]);
    assert(!strcmp(envp[0],id) && !strcmp(envp[1],"PATH=/usr/bin:/bin"));
    assert(!strcmp(envp[2],"LANG=C.UTF-8") && !envp[3]);
    assert(prctl(PR_GET_NO_NEW_PRIVS,0,0,0,0)==1);
    puts("fixed session");
    exit(0);
}
"""

POLKIT = r"""
const vm=require('node:vm'),assert=require('node:assert/strict'),fs=require('node:fs');
const rules=[], keys=['local.rog.lighting.automatic','local.rog.lighting.account',
    'local.rog.lighting.forget','org.freedesktop.policykit.exec'];
for (const file of process.argv.slice(1))
    vm.runInNewContext(fs.readFileSync(file,'utf8'), {polkit:{
        addRule:fn=>rules.push(fn),Result:{YES:'yes',NO:'no'}
    }});
assert.equal(rules.length,2);
for (const user of ['alex-x.2','other_2','third','root'])
for (const active of [true,false])
for (const local of [true,false])
for (const program of ['/opt/rog-lighting/automatic-lights','/opt/rog-lighting/account-lights',
        '/opt/rog-lighting/forget-lights','/usr/bin/python3','/usr/bin/dpkg',undefined])
for (const as of ['root',user,undefined])
for (const id of keys) {
    const data={program,user:as};
    const result=rules.map(rule=>rule({id,lookup:k=>data[k]}, {user,local,active})).find(x=>x!==undefined);
    const allowed=active && local && ['alex-x.2','other_2'].includes(user) &&
        program==='/opt/rog-lighting/automatic-lights' && as==='root' && id===keys[0];
    assert.equal(result,allowed?'yes':undefined);
}
"""


class Account(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.getuid() or os.getuid()!=os.geteuid():
            raise RuntimeError('Run tests as an ordinary user only')
        cls.bins=Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        stub=cls.bins/'stub.c'
        stub.write_text(STUB)
        wrapped=['geteuid','openat','fstat','fchown','getpwuid','getpwnam','fopen','execve']
        for name in MODES:
            flags=[] if name=='account' else ['-D'+name.upper()]
            cc=['/usr/bin/gcc','-std=gnu17','-Wall','-Wextra','-Werror','-O2',
                '-D_FORTIFY_SOURCE=3',*flags,PACK/'account-lights.c']
            subprocess.run([*cc,'-o',cls.bins/('real-'+name)],check=True)
            subprocess.run([*cc,stub,*['-Wl,--wrap='+x for x in wrapped],
                            '-o',cls.bins/name],check=True)

    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory=self.root/'usr/share/polkit-1/rules.d'
        self.directory.mkdir(parents=True)
        for folder in self.root.rglob("*"):
            folder.chmod(0o755)
        self.users=self.root/'passwd'
        self.users.write_text(USERS)
        self.rule=self.directory/(PREFIX+'1101.rules')
        self.other=self.directory/(PREFIX+'1102.rules')

    def call(self, name, rc=0, uid='1101', *, args=(), pipes=True):
        env=dict(TEST_ROOT=str(self.root),TEST_PASSWD=str(self.users),
                 SUDO_UID='1101',PYTHONPATH='ignored')
        if uid is not None:
            env['PKEXEC_UID']=uid
        p=subprocess.run([self.bins/name,*args],cwd=self.root,timeout=3,env=env,
                         stdin=subprocess.PIPE if pipes else subprocess.DEVNULL,capture_output=True)
        self.assertEqual(p.returncode,rc,(name,uid,p.stderr))
        launched=rc==0 and name in ('account','automatic')
        self.assertEqual(p.stdout,b'fixed session\n' if launched else b'')

    def test_policy(self):
        actions=ET.parse(PACK/'account.policy').getroot().findall('action')
        self.assertEqual(len(actions),3)
        for node,key in zip(actions,MODES):
            self.assertEqual(node.attrib['id'],'local.rog.lighting.'+key)
            self.assertEqual({x.tag:x.text for x in node.find('defaults')},dict(
                allow_any='no',allow_inactive='no',allow_active='no' if key=='automatic' else 'auth_admin'))
            self.assertEqual({x.attrib['key']:x.text for x in node.findall('annotate')},
                {'org.freedesktop.policykit.exec.path':'/opt/rog-lighting/'+key+'-lights'})

    def test_invocation(self):
        for name in MODES:
            self.call('real-'+name,64)
            self.call(name,64,args=['extra'])
        for name in MODES[:3]:
            for uid in (None,'','0','1103','+1101',' 1101','01101','1101x','4294967295'):
                self.call(name,64,uid)
        for name in MODES[:2]:
            self.call(name,65,pipes=False)
        self.users.write_text(USERS+'other:x:1101:1101::/:/bin/false\n')
        self.call('account',64)
        self.users.write_text('')
        self.call('account',64)
        self.assertEqual(list(self.directory.iterdir()),[])

    def test_multiuser(self):
        self.call('automatic',68)
        self.call('account')
        self.assertEqual(self.rule.stat().st_mode & 0o7777,0o644)
        self.assertEqual(self.rule.read_text().splitlines()[0],'// rog-lighting-v1 1101 alex-x.2')
        inode=self.rule.stat().st_ino
        self.call('account')
        self.assertEqual(self.rule.stat().st_ino,inode)
        self.call('automatic')
        self.call('account',uid='1102')
        subprocess.run(['node','-e',POLKIT,self.rule,self.other],check=True,timeout=5)
        self.call('forget',pipes=False)
        self.call('automatic',68)
        self.assertFalse(self.rule.exists())
        self.call('automatic',uid='1102')
        self.call('forget')
        self.assertTrue(self.other.is_file())

    def test_foreign_files(self):
        self.call('account')
        original=self.rule.read_bytes()
        self.rule.write_bytes(original+b'// manually changed\n')
        for mode in MODES[:3]:
            self.call(mode,68)
        self.rule.write_bytes(original)
        self.rule.chmod(0o666)
        self.call('automatic',68)
        self.rule.chmod(0o644)
        bad=self.directory/'foreign'
        os.link(self.rule,bad)
        self.call('forget',68)
        self.rule.unlink()
        self.rule.symlink_to(bad)
        for mode in MODES[:3]:
            self.call(mode,68)
        self.call('cleanup')
        self.assertTrue(self.rule.is_symlink())
        self.assertEqual(bad.read_bytes(),original)
        self.directory.chmod(0o777)
        self.call('account',66)
        self.directory.chmod(0o755)
        self.directory.rename(self.root/'old')
        self.directory.symlink_to(self.root/'old')
        self.call('account',66)

    def test_cleanup(self):
        self.call('account')
        self.call('account',uid='1102')
        self.users.write_text('')
        for key in ['1103','9999','1101.rules-extra']:
            (self.directory/(PREFIX+key+'.rules')).write_bytes(self.rule.read_bytes())
        unmanaged=self.directory/'48-local.rog.lighting.hardware.rules'
        unmanaged.write_text('old access package\n')
        self.call('cleanup',uid=None,pipes=False)
        self.assertFalse(self.rule.exists())
        self.assertFalse(self.other.exists())
        self.assertEqual(len(list(self.directory.iterdir())),4)
        self.assertEqual(unmanaged.read_text(),'old access package\n')


if __name__=='__main__':
    unittest.main()
