#version 300 es
// Path-traced studio shots of the demo shop's products. Original artwork, no stock photos.
precision highp float; precision highp int;
uniform int S, F; uniform vec2 R; uniform sampler2D prev; out vec4 o;
uint sd; float rnd(){ sd=sd*747796405u+2891336453u; uint w=((sd>>((sd>>28u)+4u))^sd)*277803737u; return float((w>>22u)^w)/4294967296.; }
float h3(vec3 p){ p=fract(p*.3183+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float noise(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
mat2 rot(float a){ float c=cos(a),s=sin(a); return mat2(c,-s,s,c); }
float b2(vec2 p,vec2 b){ vec2 d=abs(p)-b; return length(max(d,0.))+min(max(d.x,d.y),0.); }
float b3(vec3 p,vec3 b,float r){ vec3 d=abs(p)-b+r; return length(max(d,0.))+min(max(d.x,max(d.y,d.z)),0.)-r; }
float seg(vec3 p,vec3 a,vec3 b,float r){ vec3 q=p-a,c=b-a; return length(q-c*clamp(dot(q,c)/dot(c,c),0.,1.))-r; }
float smin(float a,float b,float k){ float h=max(k-abs(a-b),0.)/k; return min(a,b)-h*h*k*.25; }
vec2 U(vec2 a,vec2 b){ return a.x<b.x?a:b; }

vec2 mug(vec3 p){ vec2 q=vec2(length(p.xz),p.y); const float r=.6,H=1.08;
 float a=b2(q-vec2(0,.8),vec2(r,.8)-.09)-.09, b=b2(q-vec2(0,.86),vec2(r-.03,.82)-.08)-.08;
 float d=max(max(a,-b),p.y-H); vec2 m=vec2(d,1.);
 vec3 k=p-vec3(r+.0,H*.53,0); float ring=abs(b2(k.xy,vec2(.31,.31)-.17)-.17);
 float hd=max(length(max(abs(vec2(ring,k.z))-vec2(.008,.05),0.))-.018,-k.x-.02); m.x=smin(m.x,hd,.05);
 m=U(m,vec2(length(q-vec2(r-.012,H))-.026,2.)); return U(m,vec2(max(b+.004,p.y-.88),3.)); }
vec2 bottle(vec3 p){ vec2 q=vec2(length(p.xz),p.y);
 float body=b2(q-vec2(0,.78),vec2(.37,.78)-.07)-.07, neck=b2(q-vec2(0,1.6),vec2(.2,.2)); float d=smin(body,neck,.34);
 d=max(d,-(abs(p.y-.16)-.004)*.6-.0)+0.; vec2 m=vec2(d,4.);
 m=U(m,vec2(b2(q-vec2(0,1.83),vec2(.225,.0))-.022,2.)); float cap=b2(q-vec2(0,1.97),vec2(.235,.125)-.03)-.03; m=U(m,vec2(cap,5.));
 vec3 k=p-vec3(0,2.09,0); float lp=length(vec2(length(k.xy*vec2(1,1.1))-.15,max(abs(k.z)-.035,0.)))-.018; return U(m,vec2(max(lp,-k.y),2.)); }
vec2 lamp(vec3 p){ vec2 q=vec2(length(p.xz-vec2(-.35,0)),p.y); vec2 m=vec2(b2(q-vec2(0,.05),vec2(.52,.05)-.025)-.025,6.);
 m=U(m,vec2(min(seg(p,vec3(-.35,.08,0),vec3(-.35,1.72,0),.028),seg(p,vec3(-.35,1.72,0),vec3(.2,2.06,0),.028)),7.));
 m=U(m,vec2(length(p-vec3(-.35,1.72,0))-.055,7.)); vec3 s=p-vec3(.34,1.86,0); s.xy=rot(.5)*s.xy;
 float L=length(s*vec3(1,.86,1)); float dome=max(abs(L-.5)-.012,-s.y); m=U(m,vec2(dome*.9,6.)); m=U(m,vec2(length(vec2(length(s.xz)-.5,s.y))-.016,6.));
 m=U(m,vec2(b2(vec2(length(s.xz),s.y-.6),vec2(.07,.08))-.01,7.)); return U(m,vec2(length(s-vec3(0,.15,0))-.17,8.)); }
vec2 book(vec3 p,vec3 b,float c){ float cov=min(b3(p-vec3(0,b.y,0),vec3(b.x,.014,b.z),.012),b3(p+vec3(0,b.y,0),vec3(b.x,.014,b.z),.012));
 cov=min(cov,b3(p+vec3(b.x-.012,0,0),vec3(.014,b.y+.012,b.z),.012)); vec2 m=vec2(cov,c);
 m=U(m,vec2(b3(p-vec3(-.01,0,0),vec3(b.x-.03,b.y-.01,b.z-.035),.004),9.)); vec3 e=p-vec3(b.x-.17,0,0);
 return U(m,vec2(max(b3(e,vec3(.022,b.y+.021,b.z+.006),.004),-b3(e,vec3(.1,b.y+.013,b.z-.001),.001)),2.)); }
vec2 books(vec3 p){ vec3 a=p-vec3(0,.1,0); a.xz=rot(-.35)*a.xz; vec2 m=book(a,vec3(.66,.075,.9),11.); vec3 b=p-vec3(.02,.285,0); b.xz=rot(-.62)*b.xz;
 m=U(m,book(b,vec3(.66,.075,.9),10.)); vec3 c=p-vec3(-.08,.425,.1); c.xz=rot(.5)*c.xz; float t=length(max(abs(c.yz)*mat2(.866,.5,-.5,.866),0.));
 if(S==7) return m; float r=.042*smoothstep(.72,.55,c.x)+.002; float pen=max(length(c.yz)-r,abs(c.x)-.7); return U(m,vec2(pen*.6,12.)); }
vec2 beanie(vec3 p){ p.x-=.1*p.y*p.y; p.xz=rot(.4)*p.xz; float a=atan(p.z,p.x); float rib=abs(cos(a*26.)); float st=sin(p.y*74.+3.2*abs(sin(a*26.)));
 vec3 e=p-vec3(0,.34,0); float k=length(e/vec3(.72,.8,.66)); float top=smoothstep(1.15,.8,p.y); float d=(k-1.)*.62;
 d+=-.03*(rib-.5)*top-.006*st*top-.02*(noise(p*3.5)-.5); d=max(d,.1-p.y); vec2 q=vec2(length(p.xz/vec2(1.,.93)),p.y);
 float c=b2(q-vec2(.68,.27),vec2(.018,.2))-.065; c+=-.032*(rib-.5)-.006*st-.012*(noise(p*4.)-.5); return vec2(min(d,c)*.6,13.); }
vec2 tote(vec3 p){ p.yz=rot(-.07)*p.yz; float w=noise(p*vec3(2.6,2.2,1.))-.5, w2=noise(p*vec3(6.,4.,2.)+4.)-.5; float th=.07+.09*cos(clamp(p.x/.78,-1.,1.)*1.5)*cos((p.y-.5)*1.1);
 vec3 q=p-vec3(0,.82,0); q.x+=.02*sin(p.y*4.); float d=b3(q,vec3(.76,.8,max(th,.03)),.03)-.045*w-.016*w2; d=max(d,-b3(q-vec3(0,.8,0),vec3(.7,.3,max(th-.03,.005)),.01));
 vec2 m=vec2(d*.55,14.); for(float s=-1.;s<2.;s+=2.){ vec3 k=p-vec3(0,1.5,s*.09); k.z-=s*.05*k.y; float arc=abs(length(k.xy*vec2(1.,.62))-.36); float h=max(length(max(vec2(arc-.04,abs(k.z)-.004),0.))-.006,-k.y-.12); m=U(m,vec2(h*.6,14.5)); } return m; }
vec3 turn(vec3 p,vec3 at,float a){ p-=at; p.xz=rot(a)*p.xz; return p; }
vec2 thing(vec3 p){
 if(S==1) return mug(turn(p,vec3(-.1,0,0),-.45)); if(S==2) return tote(turn(p,vec3(0),.3)); if(S==3) return books(p);
 if(S==4) return beanie(p); if(S==5) return lamp(turn(p,vec3(0),2.55)); if(S==6) return bottle(p);
 vec2 m=mug(turn(p,vec3(.95,0,.75),-.5)); m=U(m,bottle(p-vec3(-.15,0,.1))); m=U(m,books(turn(p,vec3(-1.5,0,.55),.5))); m=U(m,lamp(turn(p,vec3(2.05,0,-.45),2.75))); return U(m,beanie(p/.85-vec3(-1.45,.30,.6)/.85)*vec2(.85,1)); }
vec2 map(vec3 p){ vec2 m=thing(p); return U(m,vec2(smin(p.y,p.z+2.6,1.6),0.)); }
vec3 nrm(vec3 p){ vec2 e=vec2(.0012,0); return normalize(vec3(map(p+e.xyy).x-map(p-e.xyy).x,map(p+e.yxy).x-map(p-e.yxy).x,map(p+e.yyx).x-map(p-e.yyx).x)); }

vec3 backdrop(){ return S==1?vec3(.80,.72,.58):S==2?vec3(.50,.60,.52):S==3?vec3(.82,.60,.46):S==4?vec3(.62,.68,.74):S==5?vec3(.33,.42,.47):S==6?vec3(.42,.20,.13):vec3(1.,.50,.045); }
struct M{ vec3 c; float r,f,metal; vec3 e; };
M mat(float i,vec3 p,vec3 n){ M m=M(vec3(.5),.5,.04,0.,vec3(0));
 if(i<.5){ m.c=backdrop(); m.r=.6; m.f=.015; }
 else if(i<1.5){ vec3 q=turn(p,S==1?vec3(-.1,0,0):vec3(.95,0,.75),S==1?-.45:-.5); bool inside=length(q.xz)<.575&&q.y>.05; float v=noise(q*34.),w=noise(q*61.+9.);
   m.c=inside?vec3(.86,.83,.76):mix(vec3(.60,.115,.045),vec3(.9,.84,.74),smoothstep(.80,.84,v)+smoothstep(.83,.87,w)); m.r=.09; m.f=.055; }
 else if(i<2.5){ m.c=vec3(.025); m.r=.25; } else if(i<3.5){ m.c=vec3(.035,.012,.004); m.r=.03; m.f=.03; }
 else if(i<4.5){ m.c=vec3(.74,.75,.77)*(.94+.1*noise(vec3(atan(p.z,p.x)*2.,p.y*150.,1.))); m.r=.34; m.metal=1.; }
 else if(i<5.5){ float g=noise(vec3(p.x*26.,p.y*2.5,p.z*26.)); m.c=mix(vec3(.50,.29,.13),vec3(.70,.46,.24),g); m.r=.4; }
 else if(i<6.5){ m.c=S==7?vec3(.02,.12,.15):vec3(.82,.40,.03); m.r=.3; } else if(i<7.5){ m.c=vec3(.78,.60,.32); m.r=.2; m.metal=1.; }
 else if(i<8.5){ m.c=vec3(0); m.e=vec3(7.5,4.6,2.1); }
 else if(i<9.5){ m.c=vec3(.88,.84,.74)*(.86+.2*noise(vec3(1.,p.y*260.,1.))); m.r=.8; m.f=.01; }
 else if(i<11.5){ m.c=(i<10.5?vec3(.035,.17,.19):vec3(.60,.20,.11))*(.8+.4*noise(p*150.)); m.r=.65; m.f=.02; }
 else if(i<12.5){ vec3 c=p-vec3(-.08,.425,.1); c.xz=rot(.5)*c.xz; m.c=c.x>.69?vec3(.05):c.x>.56?vec3(.78,.56,.33):c.x<-.62?vec3(.75,.3,.26):c.x<-.54?vec3(.7,.6,.35):vec3(.86,.55,.04); m.r=.35; }
 else if(i<13.5){ m.c=vec3(.46,.085,.13)*(.65+.7*noise(p*70.)); m.r=1.; m.f=.004; }
 else { vec3 q=turn(p,vec3(0),.3); float wv=.88+.07*sin(q.x*210.)+.07*sin(q.y*210.); m.c=vec3(.80,.72,.57)*wv*(.92+.16*noise(p*40.)); m.r=.95; m.f=.004;
   if(i<14.2&&q.z>0.){ vec2 u=q.xy-vec2(0,.8); float ring=abs(length(u)-.31)-.016; float mt=max(max(-u.y-.13,(abs(u.x+.07)*1.25+u.y)-.15),-9.), m2=max(-u.y-.13,abs(u.x-.12)*1.2+u.y-.06); float sun=length(u-vec2(.13,.14))-.05; if(min(min(ring,sun),min(mt,m2))<0.) m.c=vec3(.05,.15,.085)*wv; } }
 return m; }
float soft(vec3 d,vec3 k,vec2 s){ k=normalize(k); float z=dot(d,k); if(z<=0.)return 0.; vec3 x=normalize(cross(vec3(0,1,0),k)),y=cross(k,x); vec2 q=abs(vec2(dot(d,x),dot(d,y))/z); return smoothstep(s.x+.05,s.x,q.x)*smoothstep(s.y+.05,s.y,q.y); }
vec3 env(vec3 d){ vec3 c=mix(vec3(.20,.19,.18),vec3(.42,.45,.50),d.y*.5+.5); c+=soft(d,vec3(-1.,.95,.55),vec2(.55,.5))*vec3(10.5,9.7,8.6); c+=soft(d,vec3(1.,.35,.6),vec2(.16,.6))*vec3(2.6,2.8,3.1); return c*(S==5?.55:1.); }
vec3 ball(){ float z=rnd()*2.-1.,a=rnd()*6.2832; return vec3(sqrt(1.-z*z)*vec2(cos(a),sin(a)),z); }
void main(){ ivec2 px=ivec2(gl_FragCoord.xy); sd=uint(px.x)*1973u+uint(px.y)*9277u*131u+uint(F)*26699u+7u; rnd();rnd();
 vec3 ta=S==1?vec3(.08,.50,0):S==2?vec3(0,1.02,0):S==3?vec3(0,.16,.02):S==4?vec3(.05,.5,0):S==5?vec3(.1,1.16,0):S==6?vec3(0,1.04,0):vec3(-2.4,1.02,0);
 vec3 ro=S==1?vec3(.3,1.95,4.9):S==2?vec3(.2,1.5,6.2):S==3?vec3(.5,2.9,3.5):S==4?vec3(.1,1.5,4.6):S==5?vec3(.3,1.25,6.9):S==6?vec3(.3,1.7,6.3):vec3(-2.1,2.2,8.4);
 float fl=S==7?3.75:S==3?3.5:S==4?4.2:S==1?4.5:S==5?4.5:S==6?4.3:4.5; vec3 w=normalize(ta-ro),u=normalize(cross(w,vec3(0,1,0))),v=cross(u,w); vec3 sum=vec3(0);
 for(int k=0;k<2;k++){ vec2 uv=(2.*(gl_FragCoord.xy+vec2(rnd(),rnd())-.5)-R)/R.y; vec3 rd=normalize(uv.x*u+uv.y*v+fl*w); float fd=length(ta-ro)-.3; float ang=rnd()*6.2832,rr=sqrt(rnd())*.045;
  vec3 fp=ro+rd*fd/dot(rd,w), p=ro+(u*cos(ang)+v*sin(ang))*rr, d=normalize(fp-p), T=vec3(1), L=vec3(0);
  for(int b=0;b<5;b++){ float t=.0; vec2 h; bool hit=false; for(int i=0;i<170;i++){ h=map(p+d*t); if(h.x<.0006*(1.+t*.3)){hit=true;break;} t+=h.x*.85; if(t>16.)break; }
   if(!hit){ L+=T*(b==0?backdrop():env(d)); break; } p+=d*t; vec3 n=nrm(p); M m=mat(h.y,p,n); L+=T*m.e*(b==0?.55:1.); if(m.e.x>0.)break;
   float c=max(dot(n,-d),0.); float fr=m.f+(1.-m.f)*pow(1.-c,5.)*(1.-m.r*.85); vec3 j=ball();
   if(m.metal>.5||rnd()<fr){ d=normalize(reflect(d,n)+j*m.r*m.r*1.1); if(dot(d,n)<0.)d=reflect(d,n); if(m.metal>.5)T*=m.c; } else { d=normalize(n+j*.999); T*=m.c; }
   p+=n*.003; } sum+=min(L,vec3(9.)); }
 o=vec4(texelFetch(prev,px,0).rgb+sum*.5,1.); }
