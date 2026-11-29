"""VTK scene from scene.pkl: build-up by step, then turntable. Returns PIL images."""
import pickle, math, numpy as np, vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
from PIL import Image

def hexrgb(h):
    h=h.lstrip('#'); return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))

def poly_from_tris(t):
    t=np.asarray(t,dtype=np.float64).reshape(-1,3)
    pts=vtk.vtkPoints(); pts.SetData(numpy_to_vtk(t,deep=True))
    n=len(t)//3
    cells=np.hstack([np.full((n,1),3),np.arange(n*3).reshape(n,3)]).astype(np.int64).ravel()
    ca=vtk.vtkCellArray(); ca.SetCells(n,numpy_to_vtkIdTypeArray(cells,deep=True))
    p=vtk.vtkPolyData(); p.SetPoints(pts); p.SetPolys(ca)
    cl=vtk.vtkCleanPolyData(); cl.SetInputData(p); cl.Update()
    nm=vtk.vtkPolyDataNormals(); nm.SetInputConnection(cl.GetOutputPort()); nm.SetFeatureAngle(35); nm.SplittingOn(); nm.Update()
    return nm.GetOutput()

def poly_from_line(pts,r):
    vp=vtk.vtkPoints()
    for p in pts: vp.InsertNextPoint(*p)
    ln=vtk.vtkPolyLine(); ln.GetPointIds().SetNumberOfIds(len(pts))
    for i in range(len(pts)): ln.GetPointIds().SetId(i,i)
    ca=vtk.vtkCellArray(); ca.InsertNextCell(ln)
    p=vtk.vtkPolyData(); p.SetPoints(vp); p.SetLines(ca)
    tb=vtk.vtkTubeFilter(); tb.SetInputData(p); tb.SetRadius(r); tb.SetNumberOfSides(10); tb.CappingOn(); tb.Update()
    return tb.GetOutput()

LIFT={'printed':'#4a505a'}  # lift dark nylon so it reads on black

class Scene:
    def __init__(self, pkl, W, H):
        items=pickle.load(open(pkl,'rb'))
        self.rw=vtk.vtkRenderWindow(); self.rw.SetOffScreenRendering(1); self.rw.SetSize(W,H); self.rw.SetMultiSamples(0)
        r=self.r=vtk.vtkRenderer(); self.rw.AddRenderer(r)
        r.SetBackground(0,0,0)
        r.SetUseFXAA(True)
        self.actors=[]
        allp=[]
        for it in items:
            if it['tris'] is not None and len(it['tris']): pd=poly_from_tris(it['tris']); allp.append(np.asarray(it['tris']).reshape(-1,3))
            elif it['line']: pd=poly_from_line(it['line'], max(0.6,it['width']*0.55)); allp.append(np.asarray(it['line']))
            else: continue
            m=vtk.vtkPolyDataMapper(); m.SetInputData(pd)
            a=vtk.vtkActor(); a.SetMapper(m)
            c=hexrgb(LIFT.get(it['group'],it['color'])); pr=a.GetProperty(); pr.SetColor(*c)
            pr.SetSpecular(0.45 if it['group'] in('motor','hw','prop') else 0.25); pr.SetSpecularPower(40)
            pr.SetDiffuse(0.85); pr.SetAmbient(0.12)
            if it['alpha']<1: pr.SetOpacity(it['alpha'])
            r.AddActor(a); self.actors.append((it,a))
        P=np.vstack(allp); self.lo,self.hi=P.min(0),P.max(0); self.c=(self.lo+self.hi)/2; self.R=np.linalg.norm(self.hi-self.lo)/2
        self.steps=sorted(set(it['step'] for it,_ in self.actors))
        r.RemoveAllLights()
        for pos,inten,col in [((1,-1,1.4),0.9,(1,1,1)),((-1.2,-0.6,0.6),0.45,(0.85,0.9,1)),((0,1.4,0.8),0.8,(1,0.95,0.9)),((0,0,-1),0.25,(1,1,1))]:
            L=vtk.vtkLight(); L.SetLightTypeToSceneLight(); L.PositionalOff()
            L.SetPosition(*(self.c+np.array(pos)*self.R*4)); L.SetFocalPoint(*self.c); L.SetIntensity(inten); L.SetColor(*col); r.AddLight(L)
        self.cam=r.GetActiveCamera(); self.cam.SetViewAngle(28)
        self.w2i=vtk.vtkWindowToImageFilter(); self.w2i.SetInput(self.rw); self.w2i.SetInputBufferTypeToRGB(); self.w2i.ReadFrontBufferOff()

    def pose(self, az, el=24, dist=3.0, look_dz=0.0):
        a,e=math.radians(az),math.radians(el); d=self.R*dist
        c=self.c+np.array([0,0,look_dz*self.R])
        self.cam.SetFocalPoint(*c); self.cam.SetPosition(c[0]+d*math.cos(e)*math.cos(a), c[1]+d*math.cos(e)*math.sin(a), c[2]+d*math.sin(e))
        self.cam.SetViewUp(0,0,1); self.r.ResetCameraClippingRange()

    def build(self, progress):
        """progress in steps (float). Parts of step s fall in during [s-1, s]."""
        for it,a in self.actors:
            k=progress-(it['step']-1)
            if k<=0: a.SetVisibility(0); continue
            a.SetVisibility(1); k=min(1,k); e=1-(1-k)**3
            a.SetPosition(0,0,(1-e)*self.R*0.9)
            a.GetProperty().SetOpacity(min(1,k*2.5)*it['alpha'])

    def snap(self):
        self.rw.Render(); self.w2i.Modified(); self.w2i.Update()
        im=self.w2i.GetOutput(); x,y,_=im.GetDimensions()
        from vtk.util.numpy_support import vtk_to_numpy
        arr=vtk_to_numpy(im.GetPointData().GetScalars()).reshape(y,x,-1)[::-1]
        return Image.fromarray(arr[...,:3].copy(),'RGB')
