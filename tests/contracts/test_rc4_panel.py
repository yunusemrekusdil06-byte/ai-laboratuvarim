"""RC4 V4 panel ownership and deterministic state transitions."""
from pathlib import Path
import subprocess

STATIC = Path(__file__).resolve().parents[2] / "gokboru" / "static"


def run_node(script, *paths):
    subprocess.run(["node", "-e", script, *map(str, paths)], check=True,
                   capture_output=True, text=True, timeout=30)


def test_rc4_v4_drawer_policy_mode_mobile_and_resize():
    run_node(r"""
const assert=require('node:assert/strict');
const {createPanelController}=require(process.argv[1]);
let mode='genel', mobile=false, left=false, right=false;
const state={workspaceOpen:false,devPanelOpen:false};
const flags=[];
const ctl=createPanelController({
  state,getMode:()=>mode,isMobile:()=>mobile,getLeftOpen:()=>left,
  renderLeft:(open)=>{left=open;flags.push(['left',open]);},
  renderRight:(open)=>{right=open;flags.push(['right',open]);}
});
const check=(l,r)=>{assert.equal(left,l);assert.equal(right,r);assert.equal(state.devPanelOpen,r);assert.equal(state.workspaceOpen,false);};
assert.equal(ctl.setRightOpen(true),false);check(false,false);
mode='gelistirme';
ctl.setRightOpen(true);ctl.setLeftOpen(true);check(true,true);
// On desktop both can coexist. When resized to a phone, keep the developer panel.
mobile=true;ctl.reconcileViewport();check(false,true);
assert.equal(ctl.setLeftOpen(true),true);check(true,false);
assert.equal(ctl.setRightOpen(),true);check(false,true);
assert.equal(ctl.setRightOpen(),false);check(false,false);
ctl.setLeftOpen();check(true,false);
ctl.setRightOpen(true);check(false,true);
mode='genel';ctl.reconcileViewport();check(false,false);
assert.equal(ctl.setRightOpen(true),false);check(false,false);
assert.equal(ctl.setLeftOpen(true),true);check(true,false);
assert.ok(flags.length>=10);
""", STATIC / "studio.js")


def test_rc4_v3_respects_explicit_v4_drawer_owner():
    run_node(r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
function fixture(owner){
  const events={};let created=0,mutated=0,modeChanged=0;
  const drawer={
    getAttribute:(name)=>name==='data-panel-controller'?owner:null,
    classList:{add:()=>{mutated++;}},
    querySelector:()=>null
  };
  const document={
    readyState:'loading',
    addEventListener:(name,fn)=>{events[name]=fn;},
    getElementById:(id)=>id==='workspaceDrawer'?drawer:null,
    createElement:()=>{created++;throw Error('V3 mount attempted');}
  };
  const window={
    addEventListener:(name,fn)=>{events[name]=fn;},
    GokboruModeV3:{getMode:()=> 'gelistirme',setMode:()=>{modeChanged++;}}
  };
  vm.runInContext(source,vm.createContext({window,document}));
  return {events,window,counts:()=>[created,mutated,modeChanged]};
}
const modern=fixture('glass-v4');
modern.events.DOMContentLoaded();
modern.events['gokboru:mode-change']({detail:{mode:'gelistirme'}});
modern.window.GokboruDualPanelV3.syncMode('genel');
assert.equal(modern.window.GokboruDualPanelV3.loadCode('<p>fixture</p>','test'),false);
assert.deepEqual(modern.counts(),[0,0,0]);
// V3 remains eligible on a page that explicitly does not use V4.
const legacy=fixture('legacy-v3');
assert.throws(()=>legacy.events.DOMContentLoaded(),/V3 mount attempted/);
assert.deepEqual(legacy.counts(),[1,1,0]);
""", STATIC / "dual_panel_v3.js")
