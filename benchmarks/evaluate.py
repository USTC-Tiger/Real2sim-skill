"""Single-view outer-silhouette diagnostics, not 3D/physical ground-truth accuracy."""
from pathlib import Path
import argparse,json,sys
import numpy as np
from scipy import ndimage
from PIL import Image
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"scripts"))
from compare_views import compare
from _common import write_json,digest

def largest(mask):
    labels,n=ndimage.label(mask)
    if not n:raise ValueError("No foreground mask")
    areas=np.bincount(labels.ravel());areas[0]=0
    return ndimage.binary_fill_holes(labels==areas.argmax())

def box(mask):
    yy,xx=np.nonzero(mask)
    return [int(xx.min()),int(yy.min()),int(xx.max())+1,int(yy.max())+1]

def align_iou(reference,model):
    ra=box(reference);ma=box(model)
    reference=reference[ra[1]:ra[3],ra[0]:ra[2]];model=model[ma[1]:ma[3],ma[0]:ma[2]]
    size=600
    images=[]
    for mask in [reference,model]:
        im=Image.fromarray(mask.astype(np.uint8)*255)
        im=im.resize((round(im.width*size/im.height),size),Image.Resampling.NEAREST)
        images.append(im)
    width=max(i.width for i in images)+20;arrays=[]
    for im in images:
        canvas=Image.new("L",(width,size+20));canvas.paste(im,((width-im.width)//2,10));arrays.append(np.array(canvas)>0)
    a,b=arrays
    return float(np.logical_and(a,b).sum()/np.logical_or(a,b).sum())

def main():
    p=argparse.ArgumentParser();p.add_argument("--revision",default="v1");args=p.parse_args()
    cases=json.loads((ROOT/"cases.json").read_text())["cases"];rows=[];pairs=[]
    for case in cases:
        name=case["id"];path=ROOT/"inputs"/case["file"];rgb=np.array(Image.open(path).convert("RGB")).astype(float)
        if name=="soft":
            mask=(rgb[:,:,0]>70)&(rgb[:,:,1]>40)&(rgb[:,:,0]>rgb[:,:,1]*1.1)&(rgb[:,:,2]<rgb[:,:,1]*.55)
            roi=np.zeros(mask.shape,bool);roi[450:1030,190:660]=True;mask&=roi
            caveat="Occluded object and unknown size: visible-region diagnostic, not full-shape accuracy"
        else:
            mask=rgb.min(2)<247;caveat="White-background threshold and filled outer silhouette; ignores internal holes/texture"
        mask=largest(ndimage.binary_closing(mask,iterations=2))
        model=largest(np.array(Image.open(ROOT/"work"/name/"renders/silhouette.png"))>0)
        crop=box(mask);iou=align_iou(mask,model)
        Image.fromarray(mask.astype(np.uint8)*255).save(ROOT/"results"/(name+"-photo-mask.png"))
        rows.append({"case":name,"outer_silhouette_iou":iou,"measurement_scope":caveat,"camera_fitted_on_reference":True,"held_out_view":False,"reference_sha256":digest(path),"full_3d_accuracy_known":False})
        pairs.append({"label":name+" / outer silhouette IoU "+format(iou,".3f"),"reference":"../inputs/"+case["file"],"render":"../work/"+name+"/renders/front.png","reference_crop":crop})
    manifest={"title":"Real2sim-skill: public-image pilot","note":"Left: web photo. Right: actual model. Nominal scale; one-view diagnostic only.","pairs":pairs}
    write_json(ROOT/"results/comparison.json",manifest,True)
    overview=ROOT/"results"/("overview-"+args.revision+".png")
    if overview.exists():raise FileExistsError("Use a new result directory/revision before rerunning evaluation")
    compare(ROOT/"results/comparison.json",overview)
    write_json(ROOT/"results/visual-metrics.json",rows,True)
    print(json.dumps(rows,indent=2))
if __name__=="__main__":main()
