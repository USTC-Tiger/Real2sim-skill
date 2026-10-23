"""Versioned pilot adapter: Isaac Sim 4.5 / OmniGibson 3.7. Not a universal backend."""
from pathlib import Path
import argparse,os,json,time,traceback
for key in ["OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"]:os.environ.setdefault(key,"1")
import numpy as np
import torch as th
th.set_num_threads(1)
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument("--mode",choices=["rigid","soft"],required=True);args=parser.parse_args()
os.environ["OMNIGIBSON_HEADLESS"]="True"
import omnigibson as og
from omnigibson.macros import gm
gm.HEADLESS=True;gm.ENABLE_FLATCACHE=False;gm.USE_GPU_DYNAMICS=args.mode=="soft"
reports={};launch_start=time.perf_counter()

def author(case):
    from pxr import Usd,UsdGeom,UsdPhysics,UsdShade,PhysxSchema,Gf,Sdf,Vt,Tf
    folder=ROOT/"work"/case["id"];data=np.load(folder/"meshes/geometry.npz");index=json.loads((folder/"meshes/index.json").read_text())
    path=folder/"models/runtime.usd";stage=Usd.Stage.CreateNew(str(path));UsdGeom.SetStageMetersPerUnit(stage,1);UsdGeom.SetStageUpAxis(stage,"Z");export_names={}
    root=UsdGeom.Xform.Define(stage,"/Asset");stage.SetDefaultPrim(root.GetPrim());soft=case["kind"]=="deformable"
    mats={}
    for name,color in index["palette"].items():
        mat=UsdShade.Material.Define(stage,"/Asset/Looks/"+name);sh=UsdShade.Shader.Define(stage,mat.GetPath().AppendChild("Shader"))
        sh.CreateIdAttr("UsdPreviewSurface");sh.CreateInput("diffuseColor",Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color));sh.CreateInput("roughness",Sdf.ValueTypeNames.Float).Set(.45)
        mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(),"surface");mats[name]=mat
    def mesh_at(location,v,f,n=None):
        original=location;location="/"+"/".join(Tf.MakeValidIdentifier(segment) for segment in location.split("/") if segment)
        if stage.GetPrimAtPath(location):raise ValueError("Normalized USD identifier collision: "+location)
        export_names[original]=location
        m=UsdGeom.Mesh.Define(stage,location);m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(v.astype(np.float32)));m.CreateFaceVertexCountsAttr([3]*len(f));m.CreateFaceVertexIndicesAttr(f.reshape(-1).tolist());m.CreateSubdivisionSchemeAttr("none")
        if n is not None:
            if case["kind"]=="articulated":
                normal=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]);normal/=np.linalg.norm(normal,axis=1)[:,None]
                m.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.repeat(normal,3,axis=0).astype(np.float32)));m.SetNormalsInterpolation("faceVarying")
            else:m.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(n.astype(np.float32)));m.SetNormalsInterpolation("vertex")
        return m
    if soft:
        from omni.physx.scripts import deformableUtils
        m=mesh_at("/Asset/Skin",data["v0"],data["f0"],data["n0"]);UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mats["brown"])
        v=data["v0"];uv=np.c_[(np.arctan2(v[:,1],v[:,0])+np.pi)/(2*np.pi),v[:,2]/case["dimensions_m"][2]].astype(np.float32)
        UsdGeom.PrimvarsAPI(m).CreatePrimvar("st",Sdf.ValueTypeNames.TexCoord2fArray,"vertex").Set(Vt.Vec2fArray.FromNumpy(uv))
        sh=UsdShade.Shader(stage.GetPrimAtPath("/Asset/Looks/brown/Shader"));reader=UsdShade.Shader.Define(stage,"/Asset/Looks/brown/Reader");reader.CreateIdAttr("UsdPrimvarReader_float2");reader.CreateInput("varname",Sdf.ValueTypeNames.Token).Set("st");reader.CreateOutput("result",Sdf.ValueTypeNames.Float2)
        tex=UsdShade.Shader.Define(stage,"/Asset/Looks/brown/Tex");tex.CreateIdAttr("UsdUVTexture");tex.CreateInput("file",Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath("../textures/surface.png"));tex.CreateInput("sourceColorSpace",Sdf.ValueTypeNames.Token).Set("sRGB");tex.CreateInput("st",Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(),"result");tex.CreateOutput("rgb",Sdf.ValueTypeNames.Float3);sh.GetInput("diffuseColor").ConnectToSource(tex.ConnectableAPI(),"rgb")
        deformableUtils.add_deformable_body_material(stage,"/Asset/Looks/Soft",youngs_modulus=80000.,poissons_ratio=.4,density=300.,dynamic_friction=.6,elasticity_damping=.005,damping_scale=.05)
        UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(UsdShade.Material(stage.GetPrimAtPath("/Asset/Looks/Soft")),UsdShade.Tokens.weakerThanDescendants,"physics")
        assert deformableUtils.add_physx_deformable_body(stage,m.GetPath(),simulation_hexahedral_resolution=16,solver_position_iteration_count=50,collision_simplification=True,collision_simplification_target_triangle_count=2000,self_collision=False)
        PhysxSchema.PhysxCollisionAPI(m.GetPrim()).CreateContactOffsetAttr(.0002)
    else:
        if index["joints"]:UsdPhysics.ArticulationRootAPI.Apply(root.GetPrim())
        for name,link in index["links"].items():
            x=UsdGeom.Xform.Define(stage,"/Asset/"+name);x.AddTranslateOp().Set(Gf.Vec3d(*link["origin"]));UsdPhysics.RigidBodyAPI.Apply(x.GetPrim());UsdPhysics.MassAPI.Apply(x.GetPrim()).CreateMassAttr(link["mass"])
        for i,p in enumerate(index["parts"]):
            m=mesh_at("/Asset/"+p["link"]+"/visuals/"+p["id"],data["v"+str(i)],data["f"+str(i)],data["n"+str(i)]);UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mats[p["material"]])
        for i,p in enumerate(index["collisions"]):
            m=mesh_at("/Asset/"+p["link"]+"/collisions/c"+str(i),data["cv"+str(i)],data["cf"+str(i)]);m.CreateVisibilityAttr("invisible");UsdPhysics.CollisionAPI.Apply(m.GetPrim());UsdPhysics.MeshCollisionAPI.Apply(m.GetPrim()).CreateApproximationAttr("convexHull");PhysxSchema.PhysxCollisionAPI.Apply(m.GetPrim()).CreateContactOffsetAttr(.00015)
        for p in index["joints"]:
            joint=UsdPhysics.PrismaticJoint.Define(stage,"/Asset/base_link/"+p["id"]);joint.CreateBody0Rel().SetTargets(["/Asset/base_link"]);joint.CreateBody1Rel().SetTargets(["/Asset/"+p["child"]]);joint.CreateAxisAttr("Y");joint.CreateLowerLimitAttr(0);joint.CreateUpperLimitAttr(p["stroke"]);joint.CreateLocalPos0Attr(Gf.Vec3f(*index["links"][p["child"]]["origin"]));joint.CreateLocalPos1Attr(Gf.Vec3f(0));joint.CreateLocalRot0Attr(Gf.Quatf(0,Gf.Vec3f(0,0,1)));joint.CreateLocalRot1Attr(Gf.Quatf(0,Gf.Vec3f(0,0,1)));PhysxSchema.JointStateAPI.Apply(joint.GetPrim(),"linear")
    stage.GetRootLayer().Save();(folder/"reports/export-names.json").write_text(json.dumps(export_names,indent=2));return path

def render(case,position=(0,0,.005)):
    from pxr import Gf,UsdGeom
    folder=ROOT/"work"/case["id"];data=np.load(folder/"meshes/geometry.npz");index=json.loads((folder/"meshes/index.json").read_text())
    points=np.concatenate([data["v"+str(i)]+np.array(index["links"][p["link"]]["origin"])+position for i,p in enumerate(index["parts"])])
    extent=points.max(0)-points.min(0);focus=(points.min(0)+points.max(0))/2;d=max(extent)*6
    yaw,pitch,roll=np.radians([case["camera"][x] for x in ["yaw","pitch","roll"]]);eye=focus+d*np.array([np.sin(yaw)*np.cos(pitch),-np.cos(yaw)*np.cos(pitch),np.sin(pitch)])
    forward=(focus-eye)/d;right=np.cross(forward,[0,0,1]);right/=np.linalg.norm(right);up=np.cross(right,forward);up=up*np.cos(roll)+right*np.sin(roll)
    q=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*focus),Gf.Vec3d(*up)).GetInverse().ExtractRotationQuat()
    cam=og.sim.viewer_camera;cam.image_width=1200;cam.image_height=1000;cam.focal_length=70;cam.set_position_orientation(position=th.tensor(eye),orientation=th.tensor(list(q.GetImaginary())+[q.GetReal()]))
    camera=UsdGeom.Camera(og.sim.stage.GetPrimAtPath(cam.prim_path));camera.CreateVerticalApertureAttr(float(camera.GetHorizontalApertureAttr().Get())*1000/1200)
    for _ in range(30):og.sim.render()
    rgb=cam.get_obs()[0]["rgb"].cpu().numpy()[...,:3].astype(np.uint8)
    camera=UsdGeom.Camera(og.sim.stage.GetPrimAtPath(cam.prim_path));ha=float(camera.GetHorizontalApertureAttr().Get());va=float(camera.GetVerticalApertureAttr().Get())
    f=(focus-eye);f/=np.linalg.norm(f);r=np.cross(f,up);r/=np.linalg.norm(r);u=np.cross(r,f)
    def project(v):
        p=v-eye;z=p@f
        return np.c_[600+(p@r)/z*70/ha*1200,500-(p@u)/z*70/va*1000]
    projected=project(points);box=[max(0,int(projected[:,0].min())-12),max(0,int(projected[:,1].min())-12),min(1200,int(projected[:,0].max())+13),min(1000,int(projected[:,1].max())+13)]
    Image.fromarray(rgb).crop(box).save(folder/"renders/front.png")
    mask=Image.new("1",(1200,1000));draw=ImageDraw.Draw(mask)
    for i,p in enumerate(index["parts"]):
        pts=project(data["v"+str(i)]+np.array(index["links"][p["link"]]["origin"])+position)
        for face in data["f"+str(i)]:draw.polygon([tuple(v) for v in pts[face]],fill=1)
    mask.crop(box).convert("L").save(folder/"renders/silhouette.png")
    return {"camera":case["camera"],"rest_shape_render":True,"crop_pixels":box}

try:
    og.launch(physics_dt=1/240,rendering_dt=1/60,sim_step_dt=1/60,device="cuda:0" if args.mode=="soft" else "cpu")
    from pxr import UsdGeom,UsdLux,UsdPhysics,PhysxSchema,Gf
    cases=json.loads((ROOT/"cases.json").read_text())["cases"];cases=[c for c in cases if (c["kind"]=="deformable")== (args.mode=="soft")]
    natives={c["id"]:author(c) for c in cases}
    configs=[] if args.mode=="soft" else [{"type":"USDObject","name":c["id"],"usd_path":str(natives[c["id"]]),"fixed_base":c["id"]=="drawers","position":[0,0,.005],"abilities":{}} for c in cases]
    env=og.Environment(configs={"env":{"action_frequency":60,"rendering_frequency":60,"physics_frequency":240,"device":"cuda:0" if args.mode=="soft" else "cpu"},"scene":{"type":"Scene"},"robots":[],"objects":configs})
    startup=time.perf_counter()-launch_start
    for p in og.sim.stage.Traverse():
        if p.IsA(UsdLux.DomeLight):
            from pxr import Sdf
            l=UsdLux.DomeLight(p);l.CreateTextureFileAttr().Set(Sdf.AssetPath(""));l.CreateIntensityAttr(700);l.CreateColorAttr(Gf.Vec3f(1))
    if args.mode=="rigid":
        for case in cases:
            start=time.perf_counter();obj=env.scene.object_registry("name",case["id"])
            for other in cases:
                instance=env.scene.object_registry("name",other["id"])
                instance.set_position_orientation(position=th.tensor([0.,0.,.005] if other==case else [3.,0.,.005]))
                UsdGeom.Imageable(instance.prim).CreateVisibilityAttr("inherited" if other==case else "invisible")
            for _ in range(3):og.sim.step()
            actual={"loader":"USDObject","joint_count":len(obj.joints),"collision_count":sum(len(l.collision_meshes) for l in obj.links.values())}
            actual.update(render(case,position=tuple(obj.get_position_orientation()[0].cpu().numpy())))
            for _ in range(90):og.sim.step()
            lo,hi=obj.aabb;actual["finite_settle"]=bool(th.isfinite(lo).all() and th.isfinite(hi).all());actual["settled_min_z_m"]=float(lo[2]);assert actual["finite_settle"] and float(lo[2])>-.005
            if case["id"]=="drawers":
                assert len(obj.joints)==6
                moves={}
                for name,j in obj.joints.items():
                    child=name.removeprefix("j_");p0=obj.links[child].get_position_orientation()[0].clone();j.set_pos(.08)
                    for _ in range(2):og.sim.step()
                    delta=obj.links[child].get_position_orientation()[0]-p0
                    assert np.allclose(delta.cpu().numpy(),[0,-.08,0],atol=.002),(name,delta)
                    moves[name]=delta.cpu().tolist();j.set_pos(0)
                actual["joint_translation_checks"]=moves
            actual.update(physics_checks_passed=True,robot_task_validated=False,estimated_properties=True,elapsed_runtime_render_s=time.perf_counter()-start,shared_engine_startup_s=startup)
            reports[case["id"]]=actual;print("CASE_PASS",case["id"],flush=True)
    else:
        start=time.perf_counter();case=cases[0];stage=og.sim.stage;og.sim.stop();og.sim._physics_context.set_gravity(0)
        root=UsdGeom.Xform.Define(stage,"/World/PilotSoft");root.GetPrim().GetReferences().AddReference(str(natives["soft"]));root.AddTranslateOp().Set(Gf.Vec3d(0,0,.005))
        for sign,label in [(-1,"left"),(1,"right")]:
            cube=UsdGeom.Cube.Define(stage,"/World/pad_"+label);cube.CreateSizeAttr(1);xf=UsdGeom.Xformable(cube);xf.AddTranslateOp().Set(Gf.Vec3d(sign*.04,0,.04));xf.AddScaleOp().Set(Gf.Vec3f(.006,.09,.1));UsdPhysics.CollisionAPI.Apply(cube.GetPrim());UsdPhysics.RigidBodyAPI.Apply(cube.GetPrim()).CreateKinematicEnabledAttr(True);UsdGeom.Imageable(cube).CreateVisibilityAttr("invisible")
        og.sim.play();import omni.physics.tensors as tensors
        view=tensors.create_simulation_view("torch");view.set_subspace_roots("/");body=view.create_soft_body_view("/World/PilotSoft/Skin");pads=view.create_rigid_body_view("/World/pad_*");view.initialize_kinematic_bodies();indices=th.arange(pads.count,dtype=th.int32,device="cuda:0");targets=pads.get_transforms().clone();signs=th.sign(targets[:,0])
        for _ in range(60):og.sim.step()
        initial=body.get_sim_nodal_positions()[0].clone();region=(initial[:,2]>.025)&(initial[:,2]<.055)
        def width():
            v=body.get_sim_nodal_positions()[0][region,0];return float(th.quantile(v,.95)-th.quantile(v,.05))
        baseline=width();actual=render(case)
        for gap,steps in [(.028,90),(.07,90)]:
            start_gap=.07 if gap<.04 else .028
            for i in range(steps):
                g=start_gap+(gap-start_gap)*(i+1)/steps;targets[:,0]=signs*(g/2+.003);pads.set_transforms(targets,indices);og.sim.step()
            for _ in range(90 if gap<.04 else 180):og.sim.step()
            if gap<.04:compressed=width()
        recovered=width();recovery=1-abs(recovered-baseline)/max(baseline-compressed,1e-8);compression=(baseline-compressed)/baseline
        assert compression>.05 and recovery>.7,(compression,recovery)
        actual.update(physics_checks_passed=True,real_contact_compression=True,zero_gravity_fixture=True,simulation_nodes=int(body.get_sim_nodal_positions().shape[1]),compression_fraction=compression,recovery_fraction=recovery,robot_task_validated=False,material_parameters_estimated=True,elapsed_runtime_render_s=time.perf_counter()-start,shared_engine_startup_s=startup,gravity_stability_tested=False)
        reports["soft"]=actual;print("CASE_PASS soft",flush=True)
except BaseException as exc:
    reports["error"]={"message":repr(exc),"traceback":traceback.format_exc()};traceback.print_exc()
finally:
    (ROOT/"results").mkdir(exist_ok=True)
    (ROOT/"results"/(args.mode+"-runtime.json")).write_text(json.dumps(reports,indent=2))
    failed="error" in reports
    if og.app is not None:
        try:og.shutdown()
        except SystemExit:raise SystemExit(1 if failed else 0)
    if failed:raise SystemExit(1)
