"""Draw the nominal longitudinal section and measured rear returns, in millimetres."""
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle

from verify import analyse, np, LASER_X, HALF_LENGTH, HALF_WIDTH
from mount_report import MESH, MODEL, PLANE, digest


def cut(folder):
    mesh = folder/'limo_base.dae'
    if digest(mesh) != MESH or digest(folder/'limo_four_diff.xacro') != MODEL:
        raise ValueError('Unexpected CAD source')
    c, s = math.cos(1.57), math.sin(1.57)
    for _, node in ET.iterparse(str(mesh)):
        if not node.tag.endswith('}geometry'):
            continue
        model = node.find('{*}mesh')
        v = np.fromstring(model.find('{*}source/{*}float_array').text, sep=' ').reshape(-1,3)
        v[:,:2] = v[:,:2] @ np.array([[c, s],[-s, c]])
        if v[:,1].min()<=0<v[:,1].max():
            tri = model.find('{*}triangles')
            stride = len(tri.findall('{*}input'))
            index = np.fromstring(tri.find('{*}p').text, dtype=int, sep=' ').reshape(-1,stride)[:,0]
            a = v[index].reshape(-1,3,3)
            b = np.roll(a,1,axis=1)
            cross = (a[:,:,1]>0)!=(b[:,:,1]>0)
            a,b = a[cross], b[cross]
            points = a + (b-a)*a[:,1:2]/(a[:,1:2]-b[:,1:2])
            if len(points):
                yield node.get('id'), (1000*points[:,[0,2]]).reshape(-1,2,2)
        node.clear()


if __name__ == '__main__':
    pieces = dict(cut(Path(sys.argv[1])))
    x,z = LASER_X*1000, PLANE*1000
    panel = pieces['geometry93']
    if not any((p[1]>z)!=(q[1]>z) for p,q in panel):
        raise ValueError('Panel does not cross the reference plane')

    results, a, arrays = analyse(Path.home()/'.local/state/limo-nav')
    ink, gray = '#112d49', '#506882'
    teal, orange, red = '#007974','#af4304','#ba314a'
    fig = plt.figure(figsize=(13,6.6),facecolor='white')
    def label(x,y,t,size=11,weight='normal',color=ink):
        fig.text(x,y,t,size=size,weight=weight,color=color)
    label(.052,.93,'LM-003520     /     14–15 DEC 2026     /     STATIONARY LiDAR',11,'bold',teal)
    label(.052,.852,'Why the rear view stays blocked',23,'bold')
    label(.052,.797,'The same short returns recur even when the box and surrounding surfaces change.',12,color=gray)
    label(.052,.701,'1   Side section of the chassis drawing',14,'bold')
    label(.556,.701,'2   Rear readings across 505 scans',14,'bold')
    left = fig.add_axes([.055,.282,.416,.366])
    right = fig.add_axes([.582,.282,.364,.366])
    for ax in [left,right]:
        ax.set_facecolor('#f4f7fb')
        ax.set_axisbelow(True)
        ax.tick_params(length=0,pad=6,colors=gray,labelsize=9)
        for sp in ax.spines.values():
            sp.set_visible(False)
    left.set_xlim(14,167)
    left.set_ylim(84,152.4)
    left.set_aspect('equal')
    left.set_xticks([])
    left.set_yticks([])
    for key,lines in pieces.items():
        color, lw = ('#7690ab',.8)
        if key=='geometry985':
            color, lw = teal,1.3
        if key=='geometry93':
            color,lw = red,3.8
        left.add_collection(LineCollection(lines,linewidths=lw,colors=color))
    edge = pieces['geometry93'][0,0,0]
    left.plot([edge,166],[z,z],color=ink,ls='--',lw=1.1)
    left.scatter(x,z,s=45,c=ink,zorder=4)
    left.scatter(edge,z,s=40,c=red,zorder=5)
    left.annotate('',xy=(edge,102),xytext=(x,102),arrowprops=dict(arrowstyle='<->',color=ink))
    for pos in [edge,x]:
        left.plot([pos,pos],[102,z],color=ink,ls=':',lw=.9)
    left.text((edge+x)/2,96,f'{x-edge:.1f} mm',ha='center',color=ink,size=11,weight='bold',bbox=dict(facecolor='white',edgecolor='none',pad=1))
    for txt, color, pos, point in [('Panel',red,(50,142),(edge,124)),('LiDAR',teal,(111,142),(112,124))]:
        left.annotate(txt,xy=point,xytext=pos,ha='center',weight='bold',size=11,color=color,
                      bbox=dict(facecolor='white',edgecolor='none',pad=1.5),
                      arrowprops=dict(arrowstyle='->',color=color,lw=1.3))
    left.text(17,87,'← REAR',color=ink,weight='bold',size=9)
    left.text(164,87,'FRONT →',ha='right',color=ink,weight='bold',size=9)
    rear = abs(np.degrees(a))>=140
    angles = np.arctan2(np.sin(a[rear]),-np.cos(a[rear]))
    r = np.concatenate(arrays)[:,rear]
    edge_dist = np.minimum((HALF_LENGTH+LASER_X)/np.cos(angles),HALF_WIDTH/abs(np.sin(angles)))
    degrees = np.degrees(angles)
    order = np.argsort(degrees)
    right.fill_between(degrees[order],0,edge_dist[order]*1000,color='#d1e8ed')
    right.plot(degrees[order],edge_dist[order]*1000,color=teal,lw=1.5)
    for mask, color, alpha, size in [((r>0)&(r<=edge_dist),teal,.18,4),(r>edge_dist,orange,.88,20)]:
        row,col=np.where(mask)
        right.scatter(degrees[col],1000*r[row,col],s=size,c=color,alpha=alpha,linewidths=0)
    right.set(xlim=(40,-40),ylim=(0,505),xticks=[40,20,0,-20,-40],yticks=[0,100,200,300,400,500])
    right.set_xticklabels(['Left 40°','20°','Rear','20°','Right 40°'])
    right.grid(axis='y',lw=.6,color='#dbe4ec')
    right.set_ylabel('Distance from scanner (mm)',color=gray,size=10)
    outside = results['rear_returns']-results['in_nominal_outline']
    right.text(36,415,f'{outside} points outside',color=orange,weight='bold',size=10)
    right.text(0,193,'Inside outline',ha='center',color=teal,weight='bold',size=10)
    label(.052,.164,'The panel crosses the nominal 116 mm scan height.',10,'bold')
    label(.052,.122,'The drawing cannot identify the exact reflecting surface.',10,color=gray)
    label(.556,.164,f"{results['in_nominal_outline']:,} of {results['rear_returns']:,} readings fall inside the outline.",10,'bold')
    label(.556,.122,'No sweep showed two exterior returns in this sector.',10,color=gray)
    label(.052,.046,'Reference geometry only   /   Rear sector ±40°   /   Missing ranges omitted   /   Robot stationary throughout acquisition',9,color=gray)
    with Path(sys.argv[2]).open('xb') as f:
        fig.savefig(f,format='png',dpi=125)
