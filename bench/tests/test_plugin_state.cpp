// Host test of the plugin's pure HMI-thread policy: iba_state.h + auto_player.h driven by a
// fake backend that ACKs every native request on the next tick (what HmiMain's listeners do),
// plus the i18n table in aap_i18n.h. No HmiMain, no firmware addresses.
#include <cstdio>
#include <cstring>
#include "iba_state.h"
#include "auto_player.h"
#include "aap_i18n.h"

static int g_fails;
#define CHECK(cond, ...) do { if (cond) std::printf("  ok   " __VA_ARGS__); \
                              else { std::printf("  FAIL " __VA_ARGS__); ++g_fails; } std::printf("\n"); } while (0)

struct Fake {
  IbaState s; char msg[160]; int helper, pending_op; unsigned pending_h; unsigned seq; bool dsp; bool ack;
  Fake():helper(0),pending_op(-1),pending_h(0),seq(1),dsp(false),ack(true){msg[0]=0;}
  IbaState& state(){return s;}
  bool held(){return dsp||s.owns_resources()||s.pending();}
  bool busy(){return held();}
  bool unlimited(){return true;}
  bool preflight(int){return true;}
  void select(int){}
  void prepare(){s.checked();}
  bool restart(){return s.restart()!=0;}
  void step(int stopping,long now){
    if(pending_op>=0&&ack){s.ack((IbaOp)pending_op,pending_h,1);pending_op=-1;}   // ACK one tick later
    if(stopping)s.stopping=1;
    IbaOp op=s.next(); if(op>=IBA_WAIT)return;
    if(op==IBA_SHOW){s.issue(op,0,now);s.ack(op,0,1);dsp=true;return;}
    if(op==IBA_STOP)dsp=false;
    unsigned h=seq++; if(s.issue(op,h,now)){pending_op=op;pending_h=h;std::printf("    native op %d h=%u\n",op,h);}
  }
  const char* last_message(){return "fake failure";}
  void message(const char* m){
    if(std::strcmp(m,msg))std::printf("    UI: %s\n",m);
    std::snprintf(msg,sizeof msg,"%s",m);
  }
  int helper_status(){return helper;}
};

int main(){
  long t=0;
  g_iba_keep_audio=0;   // BT Audio default: C4 released after the start

  std::printf("start/stop with every request ACKed\n");
  { AutoPlayer p; p.reset(); Fake b;
    p.begin(b,0,t);
    for(int i=0;i<20&&p.phase!=AUTO_PLAYING;i++){t+=250;p.tick(b,t);}
    CHECK(p.phase==AUTO_PLAYING,"reaches PLAYING (phase=%d)",p.phase);
    p.stop(b,t);
    for(int i=0;i<20&&p.phase!=AUTO_IDLE;i++){t+=250;p.tick(b,t);}
    CHECK(p.phase==AUTO_IDLE,"stop returns to IDLE (phase=%d)",p.phase);
    CHECK(!b.held(),"no resources held after stop");
    CHECK(!std::strcmp(b.msg,"Stopped."),"final message \"%s\"",b.msg); }

  std::printf("a request the CIC never ACKs\n");
  { AutoPlayer q; q.reset(); Fake c; c.ack=false; t=0;
    q.begin(c,0,t);
    long stopping_at=-1, blocked_at=-1;
    for(int i=0;i<200&&blocked_at<0;i++){t+=250;q.tick(c,t);
      if(stopping_at<0&&q.phase==AUTO_STOPPING)stopping_at=t;
      if(q.phase==AUTO_BLOCKED)blocked_at=t;}
    CHECK(stopping_at>10000&&stopping_at<=11000,"10 s ACK expiry starts the stop (at %ld ms)",stopping_at);
    CHECK(blocked_at>stopping_at+20000&&blocked_at<=stopping_at+21000,
          "unconfirmed close blocks 20 s later (at %ld ms)",blocked_at);
    CHECK(q.phase==AUTO_BLOCKED&&!std::strncmp(c.msg,"Close not confirmed",19),"message \"%s\"",c.msg); }

  std::printf("i18n\n");
  CHECK(aap_lang_from_cic(1)==AAP_DE&&aap_lang_from_cic(4)==AAP_ES&&aap_lang_from_cic(17)==AAP_PT,
        "mmi.language 1/4/17 -> de/es/pt");
  CHECK(aap_lang_from_cic(8)==AAP_EN,"ambiguous value 8 stays English");
  g_lang=AAP_DE;
  CHECK(!std::strcmp(tr("Connect the phone via USB..."),"Telefon per USB verbinden..."),"tr() German");
  { char b2[64]; CHECK(!std::strcmp(tr_stage("stage 7/7: VIDEO",b2,sizeof b2),"Stufe 7/7: VIDEO"),"tr_stage() German"); }
  g_lang=AAP_EN;
  CHECK(!std::strcmp(tr("Connect"),"Connect"),"English text is its own key");

  std::printf("%s (%d failed)\n",g_fails?"FAIL":"PASS",g_fails);
  return g_fails?1:0;
}
