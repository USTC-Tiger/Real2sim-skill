"""Bounded photo-guided pilot recipes. These instances are NOT Skill defaults."""
from pathlib import Path
import argparse,shutil,sys,time,json,urllib.request
import numpy as np
import trimesh
from scipy.spatial import ConvexHull
from PIL import Image
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"scripts"))
from init_project import create_project
from _common import digest,write_json

def tube(points,r,sections=10):
    points=np.asarray(points); vv=[]
    for i,p in enumerate(points):
        tangent=points[min(i+1,len(points)-1)]-points[max(0,i-1)]
        tangent/=np.linalg.norm(tangent)
        side=np.cross(tangent,[0,1,0]);side/=np.linalg.norm(side)
        normal=np.cross(side,tangent)
        a=np.arange(sections)*2*np.pi/sections
        vv.append(p+r*(np.cos(a)[:,None]*side+np.sin(a)[:,None]*normal))
    vv=np.asarray(vv);ff=[]
    for j in range(len(points)-1):
        for k in range(sections):
            a=j*sections+k;b=j*sections+(k+1)%sections;c=b+sections;d=a+sections
            ff.extend([[a,b,c],[a,c,d]])
    for k in range(1,sections-1):ff.extend([[0,k+1,k],[(len(points)-1)*sections,(len(points)-1)*sections+k,(len(points)-1)*sections+k+1]])
    m=trimesh.Trimesh(vertices=vv.reshape(-1,3),faces=ff,process=True);m.fix_normals()
    hulls=[trimesh.Trimesh(vertices=vv[i:i+2].reshape(-1,3),process=True).convex_hull for i in range(len(points)-1)]
    return m,hulls

def notched_panel(width,height,thickness,radius):
    xs=np.r_[-width/2,np.linspace(-radius,radius,25),width/2]
    top=np.where(np.abs(xs)<radius,height-np.sqrt(np.maximum(0,radius**2-xs**2)),height)
    v=[];f=[];n=len(xs)
    for y in [0,thickness]:
        for x,z in zip(xs,top):v.extend([[x,y,0],[x,y,z]])
    o=2*n
    for i in range(n-1):
        a=2*i;b=a+2
        for q in [(a,b,b+1,a+1),(o+a,o+a+1,o+b+1,o+b),(a,o+a,o+b,b),(a+1,b+1,o+b+1,o+a+1)]:
            f.extend([[q[0],q[1],q[2]],[q[0],q[2],q[3]]])
    for q in [(0,1,o+1,o),(o-2,2*o-2,2*o-1,o-1)]:f.extend([[q[0],q[1],q[2]],[q[0],q[2],q[3]]])
    m=trimesh.Trimesh(v,f,process=True);m.fix_normals()
    hulls=[]
    for i in range(n-1):
        verts=[[x,y,z] for x,h in [(xs[i],top[i]),(xs[i+1],top[i+1])] for y in [0,thickness] for z in [0,h]]
        hulls.append(trimesh.Trimesh(vertices=verts,process=True).convex_hull)
    return m,hulls

def build(case,folder=None):
    start=time.perf_counter();name=case["id"];folder=Path(folder) if folder else ROOT/"work"/name
    if not folder.exists():create_project(folder,name,case["kind"],[ROOT/"inputs"/case["file"]])
    links={"base_link":{"origin":[0,0,0],"mass":.25}};parts=[];collisions=[];joints=[]
    palette={"white":[.84,.84,.82],"wood":[.68,.53,.34],"brown":[.34,.17,.035]}
    def add(label,m,link="base_link",material="white",hulls=None):
        parts.append((label,m,link,material))
        collisions.extend((label+"_"+str(i),h,link) for i,h in enumerate(hulls or []))
    def box(label,size,center,link="base_link",material="wood"):
        m=trimesh.creation.box(size);m.apply_translation(center);add(label,m,link,material,[m.copy()])
    if name=="mug":
        profile=np.array([[0,0],[.0335,0],[.0345,.002],[.0345,.005],[.043,.0685],[.0425,.07],[.0395,.07],[.039,.067],[.0315,.006],[0,.006]])
        body=trimesh.creation.revolve(profile,sections=96);body.fix_normals()
        hulls=[]
        for a in np.linspace(0,2*np.pi,65)[:-1]:
            v=[]
            for z,ro,ri in [(.003,.0345,.031),(.069,.043,.039)]:
                for angle in [a,a+2*np.pi/64]:
                    for r in [ri,ro]:v.append([r*np.cos(angle),r*np.sin(angle),z])
            hulls.append(trimesh.Trimesh(vertices=v,process=True).convex_hull)
        bottom=trimesh.creation.cylinder(radius=.034,height=.006,sections=64);bottom.apply_translation([0,0,.003]);hulls.append(bottom)
        add("cup_shell",body,hulls=hulls)
        angles=np.linspace(-np.radians(105),np.radians(105),41)
        points=np.c_[.045+.028*np.cos(angles),np.zeros(len(angles)),.038+.025*np.sin(angles)]
        for endpoint in [0,-1]:points[endpoint,0]=.0345+(.043-.0345)*(points[endpoint,2]-.005)/.0635-.001
        handle,hs=tube(points,.004);add("handle",handle,hulls=hs)
    elif name=="drawers":
        links["base_link"]["mass"]=1.6;W,D,H=.42,.18,.32;t=.006
        box("floor",[W,D,t],[0,0,t/2]);box("roof",[W,D,t],[0,0,H-t/2])
        box("back",[W,t,H],[0,D/2-t/2,H/2])
        for sign in [-1,1]:box("side"+str(sign),[t,D,H],[sign*(W/2-t/2),0,H/2])
        for row in [1,2]:box("shelf"+str(row),[W-2*t,D,t],[0,0,H*row/3])
        number=0
        for row,count in [(0,1),(1,2),(2,3)]:
            width=(W-2*t)/count;h=H/3-.013;depth=D-.013
            for col in range(count):
                x=-W/2+t+width*(col+.5);z=row*H/3+.006
                link="drawer_"+str(number);links[link]={"origin":[x,-D/2+.001,z],"mass":.12}
                joints.append({"id":"j_"+link,"parent":"base_link","child":link,"axis":"-Y","stroke":.12})
                panel,hs=notched_panel(width-.003,h,.004,.009)
                add("front"+str(number),panel,link,"wood",hs)
                box("bottom"+str(number),[width-.008,depth,.003],[0,depth/2,.0015],link)
                for sign in [-1,1]:box("wall"+str(number)+str(sign),[.003,depth,h-.006],[sign*(width-.008)/2,depth/2,(h-.006)/2],link)
                box("rear"+str(number),[width-.008,.003,h-.006],[0,depth-.0015,(h-.006)/2],link)
                number+=1
    else:
        W,D,H=case["dimensions_m"];z=np.linspace(0,H,65)
        radius=W/2*np.sin(np.pi*z/H)**.78
        surface=trimesh.creation.revolve(np.c_[radius,z],sections=96);surface.fix_normals()
        add("surface",surface,material="brown")
        links["base_link"]["mass"]=None
        texture=np.empty((1024,1024,3),dtype=np.uint8);rng=np.random.default_rng(0)
        texture[:]=[157,105,21]
        noise=rng.integers(-9,10,size=(1024,1024,1));texture=np.clip(texture.astype(int)+noise,0,255).astype(np.uint8)
        yy,xx=np.mgrid[0:1024,0:1024];u=xx/1023;v=1-yy/1023
        lace=(np.abs(u-.25)<.014)&(v>.27)&(v<.77)
        for band in [.31,.42,.53,.64,.73]:lace|=(np.abs(u-.25)<.060)&(np.abs(v-band)<.013)
        texture[lace]=[242,237,217];Image.fromarray(texture).save(folder/"textures/surface.png")
    arrays={};index={"parts":[],"collisions":[],"links":links,"joints":joints,"palette":palette}
    scene=trimesh.Scene()
    for i,(label,m,link,mat) in enumerate(parts):
        arrays["v"+str(i)]=m.vertices.astype(np.float32);arrays["f"+str(i)]=m.faces.astype(np.int32);arrays["n"+str(i)]=m.vertex_normals.astype(np.float32)
        index["parts"].append({"id":label,"link":link,"material":mat})
        m=m.copy();m.apply_translation(links[link]["origin"])
        m.visual=trimesh.visual.texture.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[int(c*255) for c in palette[mat]]+[255],roughnessFactor=.5))
        scene.add_geometry(m,geom_name=label,node_name=label)
    for i,(label,m,link) in enumerate(collisions):
        arrays["cv"+str(i)]=m.vertices.astype(np.float32);arrays["cf"+str(i)]=m.faces.astype(np.int32)
        index["collisions"].append({"id":label,"link":link})
    np.savez_compressed(folder/"meshes/geometry.npz",**arrays)
    write_json(folder/"meshes/index.json",index,True)
    extent=scene.bounds[1]-scene.bounds[0]
    scene.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
    (folder/"models/visual.glb").write_bytes(scene.export(file_type="glb"))
    probes={}
    if name=="mug":
        eqs=[ConvexHull(m.vertices).equations for _,m,_ in collisions]
        for label,p in [("cup_void",[0,0,.035]),("handle_void",[.060,0,.038]),("base_solid",[0,0,.002])]:
            probes[label]=any(np.all(eq[:,:3]@p+eq[:,3]<1e-8) for eq in eqs)
        assert not probes["cup_void"] and not probes["handle_void"] and probes["base_solid"],probes
    spec=json.loads((folder/"asset_spec.json").read_text());spec["dimensions_m"]=dict(zip(["width","depth","height"],map(float,extent)))
    spec["dimension_evidence"]=[{"source":"manufacturer_and_estimate" if name!="soft" else "estimate","basis":case["dimension_basis"]}]
    spec["target"]={"adapter":"native-usd","engine":"OmniGibson","engine_version":"3.7.1 / Isaac Sim 4.5","loader":"USDObject" if name!="soft" else "PhysX native FEM"}
    spec["geometry"]["route"]="photo-guided procedural pilot";spec["physics"]["model"]="FEM" if name=="soft" else "articulated_rigid" if joints else "rigid"
    spec["deliverables"].update(visual=["models/visual.glb"],source_entrypoints=["source/build_recipe.py"])
    (folder/"source/build_recipe.py").write_text(Path(__file__).read_text(),encoding="utf-8")
    (folder/"source/cases.json").write_text(json.dumps({"cases":[case]},indent=2))
    for helper in ["_common.py","init_project.py"]:
        original=ROOT.parent/"scripts"/helper
        if original.exists():shutil.copy2(original,folder/"source"/helper)
    write_json(folder/"asset_spec.json",spec,True)
    report={"case":name,"build_wall_seconds":time.perf_counter()-start,"dimensions_wdh_m":extent.tolist(),"target_dimensions_wdh_m":case["dimensions_m"],"nominal_size_error_m":(extent-np.array(case["dimensions_m"])).tolist(),"scale_error_is_contract_error_not_physical_ground_truth":True,"visual_parts":len(parts),"collision_parts":len(collisions),"joints":len(joints),"all_visual_pieces_watertight":all(m.is_watertight for _,m,_,_ in parts),"probes":probes,"estimated_physics":True}
    write_json(folder/"reports/geometry.json",report,True);return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path);parser.add_argument("--case")
    args=parser.parse_args()
    if args.project:
        cases=json.loads((ROOT/"cases.json").read_text())["cases"]
        selected=next(c for c in cases if c["id"]==args.case)
        print(json.dumps(build(selected,args.project)));return
    (ROOT/"inputs").mkdir(exist_ok=True)
    cases=json.loads((ROOT/"cases.json").read_text())["cases"]
    reports=[]
    for case in cases:
        path=ROOT/"inputs"/case["file"]
        if not path.exists():
            req=urllib.request.Request(case["image"],headers={"User-Agent":"Real2sim-skill reproducibility pilot"})
            path.write_bytes(urllib.request.urlopen(req,timeout=30).read())
        expected=case.get("sha256")
        if expected and digest(path)!=expected:raise ValueError("Reference changed; create a new benchmark revision: "+case["id"])
        reports.append(build(case));print(json.dumps(reports[-1]),flush=True)
    (ROOT/"results").mkdir(exist_ok=True);write_json(ROOT/"results/build.json",reports,True)
if __name__=="__main__":main()
