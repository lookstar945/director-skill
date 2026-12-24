// Scene units are illustrative. Static depth and receiver passes feed the moving volume.
in vec2 uv;
uniform sampler3D volume;
const vec3 eye=vec3(.37,.99,4.1);
const vec3 ice=vec3(.043,.64,.77);
const vec3 bronze=vec3(.82,.43,.17);
const float tau=6.2831853;
vec3 ray(){
    vec3 z=normalize(vec3(0,.48,0)-eye);
    vec3 x=normalize(cross(z,vec3(0,1,0)));
    return normalize(z+((uv.x-.5)*1.77778*x+(uv.y-.5)*cross(x,z))*.675);
}
vec4 n(vec3 p){return texture(volume,p/64.);}
float fb(vec3 p){return dot(vec4(n(p).r,n(2.11*p).g,n(4.31*p).b,n(8.7*p).a),vec4(.52,.28,.14,.06));}
float sq(float x){return x*x;}
float gauss(float x){return exp(-x*x);}
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*vec3(.1031,.11369,.13787));q+=dot(q,q.yzx+19.19);return fract((q.x+q.y)*q.z);}
mat2 rot(float q){return mat2(cos(q),sin(q),-sin(q),cos(q));}

#ifdef GEO
layout(location=0) out vec4 base;
layout(location=1) out vec4 bounce;
layout(location=2) out vec4 local;
float ring(vec2 p,float r,float y,float w){return length(p-vec2(r,y))-w;}
float vessel(vec3 p){
    float r=length(p.xz),a=atan(p.x,p.z);
    vec2 v=vec2(r,p.y);
    // Bellied cast bowl with fluted ribs and rolled lips.
    float bowl=max(abs(length(vec2(r,(p.y-.43)*1.82))-.782)-.034,p.y-.319)*.54;
    float ribs=pow(.5+.5*cos(24.*a),3.)*.018;
    bowl-=ribs*smoothstep(.18,.52,r)*(1.-smoothstep(.16,.22,p.y));
    float d=min(bowl,min(ring(v,.783,.312,.039),ring(v,.743,.205,.023)));
    d=min(d,ring(v,.737,.244,.037));
    d=min(d,ring(v,.54,.091,.024));
    d=min(d,ring(v,.326,.004,.04));
    d=min(d,ring(v,.252,-.04,.05));
    d=min(d,min(max(r-.16-.08*sq(cos(p.y*12.)),abs(p.y+.27)-.22),ring(v,.207,-.24,.026)));
    d=min(d,ring(v,.241,-.436,.055));
    d=min(d,max(abs(p.y+.552)-.085,r-.355-.082*cos(30.*(p.y+.62))));
    d=min(d,ring(v,.44,-.628,.042));
    // Individual raised lotus points on the rim.
    float w=mod(a+tau/32.,tau/16.)-tau/32.;
    float y=p.y-.33;
    float petal=max(abs(r-.775-y*.39)-.018,max(abs(w)*.62+y*.64-.097,-y));
    return min(d,petal*.72);
}
float chain(vec3 p){
    p.x=abs(p.x)-1.14;
    p.xy=rot(.23)*vec2(p.x,p.y+.62);
    p.z-=1.12;
    float d=5.;
    for(int j=0;j<2;j++){
        vec3 v=p;
        v.y=mod(v.y+.228+float(j)*.228,.456)-.228;
        v.y=max(abs(v.y)-.067,0.);
        v.xz=rot(1.57*float(j)+.35)*v.xz;
        d=min(d,length(vec2(length(v.xy)-.083,v.z))-.026);
    }
    return d;
}
float scene(vec3 p){return min(vessel(p),chain(p));}
vec3 normalAt(vec3 p){
    vec2 e=vec2(.0015,0);
    return normalize(vec3(scene(p+e.xyy)-scene(p-e.xyy),scene(p+e.yxy)-scene(p-e.yxy),scene(p+e.yyx)-scene(p-e.yyx)));
}
vec3 hall(vec2 p){
    float r=length(p),a=atan(p.y,p.x);
    float m=fb(vec3(p*5.,3.));
    float pat=fb(vec3(p*27.,0.));
    vec3 c=vec3(.021,.036,.052)*(.29+m);
    c*=.64+.36*smoothstep(.0,.055,abs(fract(p.x*1.24)-.5));
    c+=vec3(.011,.03,.038)*gauss((r-1.55)*1.8);
    float band=gauss((r-1.69)*8.)*.14+.35*gauss((r-1.81)*80.)+.25*gauss((r-1.55)*70.);
    band+=.28*gauss((r-1.66)*30.)*pow(max(cos(80.*a),0.),4.);
    c+=bronze*(.055+band)*(.13+1.7*m*m)*pat*smoothstep(1.15,1.54,r);
    c+=vec3(.075,.103,.116)*gauss((p.x+2.48)*3.)*max(p.y,0.)*(.4+m);
    return c;
}
void main(){
    vec3 rd=ray(),col,spill=vec3(0);
    float t=1.8;
    for(int i=0;i<119;i++){
        vec3 p=eye+rd*t;
        float d=scene(p);
        if(d<.0008||t>6.1)break;
        t+=d*.86;
    }
    float floorT=rd.y<0.?(-.669-eye.y)/rd.y:100.;
    float reflectY=0.;
    if(t>6.1||scene(eye+t*rd)>.001)t=100.;
    if(floorT<t&&floorT<8.){
        t=floorT;
        vec3 p=eye+t*rd;
        float f=fb(p*vec3(12.,0.,60.));
        col=vec3(.012,.019,.024)*(.5+f);
        reflectY=gauss(p.x*3.)*smoothstep(.4,1.7,p.z)*f*f;
        spill=ice*(.024+.37*reflectY)*gauss(p.x)*smoothstep(.34,1.4,abs(p.x));
    }else if(t>=100.){
        col=hall((uv-.5)*vec2(5.75,3.235));
        spill=ice*.013*gauss(length((uv-.5)*vec2(5.3,3.)));
    }else{
        vec3 p=eye+t*rd;
        float m=fb(p*16.);
        float grain=fb(p*135.);
        vec3 nor=normalize(normalAt(p)+.21*(n(p*103.).xyz-.5)+.17*(n(p*27.).xyz-.5));
        vec3 r=reflect(rd,nor);
        float elev=max(nor.y,0.);
        float ao=clamp(scene(p+nor*.13)/.13,.05,1.)*.72+.28;
        float rust=smoothstep(.51,.73,m*.8+grain*.2);
        vec3 metal=mix(bronze,vec3(.22,.46,.37),rust)*(.35+grain);
        vec3 key=normalize(vec3(-.65,.82,-.45));
        col=metal*(.014+.056*elev+.065*max(dot(nor,key),0.));
        col+=metal*(1.34*pow(max(dot(r,key),0.),23.)+.48*gauss((r.y-.47)*13.)+.09*gauss(r.x*3.));
        col+=vec3(.07,.13,.19)*pow(1.-max(0.,dot(nor,-rd)),3.)*elev;
        float a=atan(p.x,p.z);
        float inlay=gauss((p.y-.262)*46.)*smoothstep(.3,.59,cos(a*56.+sin(p.y*103.)*2.));
        if(abs(p.x)<.86)col+=inlay*metal*.18;
        vec3 l=vec3(0,.63,.0)-p;
        float visibility=1.;
        for(int j=1;j<=12;j++){
            float k=float(j)/13.;
            visibility=min(visibility,clamp(12.*scene(p+k*l)/k,0.,1.));
        }
        vec3 L=normalize(l);
        float power=(.9*max(dot(nor,L),0.)+5.*pow(max(dot(r,L),0.),15.)+.015)/(.25+dot(l,l));
        spill=ice*mix(metal,vec3(.85),.52)*power*visibility;
        col*=ao*(.22+.92*m);
        spill*=ao;
    }
    base=vec4(col,t);
    bounce=vec4(spill,reflectY);
    local=vec4(rd,1.);
}
#endif

#ifdef FIRE
uniform sampler2D baseTex,bounceTex,localTex;
uniform float time;
uniform int lit;
out vec4 color;
void main(){
    vec4 bg=texture(baseTex,uv);
    vec3 rd=texture(localTex,uv).xyz;
    float k=smoothstep(.1,1.,time)*(1.-smoothstep(4.4,5.7,time));
    float f=k*(1.+.13*sin(time*10.)+.1*sin(time*17.));
    vec3 col=bg.rgb+float(lit)*f*texture(bounceTex,uv).rgb;
    float T=1.;
    vec3 sum=vec3(0);
    if(abs(uv.x-.5)<.19&&k>.0){
        float dt=1.5/(-rd.z*60.);
        float start=(eye.z-.75)/(-rd.z)+dt*hash(gl_FragCoord.xy);
        for(int j=0;j<60;j++){
            float t=start+float(j)*dt;
            if(t>bg.a||T<.008)break;
            vec3 q=eye+t*rd-vec3(0,.145,0);
            float h=q.y/(.1+1.36*k);
            if(h<0.||h>1.)continue;
            q.x+=h*(.16*sin(7.*h-3.*time)+.1*sin(3.*h+time*2.));
            vec3 flow=q*vec3(4.,2.7,4.)-vec3(0,1.65*time,0);
            vec3 curl=n(flow).xyz-.5;
            q.xz+=curl.xz*(.22+.65*h);
            float field=fb(flow*2.+curl*2.)-.5;
            float d=length(q.xz)-(.32*pow(1.-h,.88)+.47*field)*sqrt(k);
            float shell=gauss(d*38.);
            float core=smoothstep(-.03,.11,-d);
            float dens=(shell*5.+core*.88+.48*gauss(d*9.))*k*(1.-smoothstep(.65,1.,h));
            float a=1.-exp(-dt*dens);
            vec3 emission=mix(vec3(.045,.21,1.0),vec3(.05,1.35,1.14),.5+.5*sin(4.*h+field*11.));
            emission+=vec3(.38,.78,1.)*(max(0.,field+.1)*3.+.62*core)*2.;
            sum+=T*a*emission*(.39+shell*.55);
            T*=1.-a;
        }
    }
    vec2 xy=(uv-.5)*vec2(4.95,2.8);
    sum+=ice*.076*f*gauss(length(xy-vec2(0,.19))*1.9);
    for(int i=1;i<=22;i++){
        float u=float(i);
        float g=fract(time*(.21+.1*sin(u))+hash(vec2(u,2.)));
        vec2 p=vec2(.62*sin(52.*u)+.1*sin(u+g*6.),1.39*g-.18);
        if(bg.a>4.+.2*sin(u)) sum+=ice*max(0.,sin(3.14*g))*k*gauss(length((xy-p)*vec2(200.,95.)));
    }
    color=vec4(sum+T*col,1.);
}
#endif
#ifdef FINISH
uniform sampler2D hdrTex;
out vec4 color;
void main(){
    vec3 c=texture(hdrTex,uv).rgb;
    for(int j=1;j<19;j++){
        float u=float(j);
        vec2 dir=vec2(.5625*cos(2.4*u),sin(2.4*u));
        c+=.013*max(texture(hdrTex,uv+dir*.003*u).rgb-.52,vec3(0.));
    }
    c*=max(.21,1.06-1.72*dot(uv-.5,uv-.5));
    c=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14);
    color=vec4(pow(clamp(c,0.,1.),vec3(.4545)),1.);
}
#endif
