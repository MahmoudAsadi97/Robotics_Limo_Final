"""Generate a local report from two or three actual, completed LiDAR observations."""
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle, Wedge
from visibility import analyse, read, np, HALF_LENGTH, HALF_WIDTH, LASER_X, STOP


def draw(paths, output):
    results = analyse(paths, .75)
    data = results['measurements']
    blue, grey, red, teal, ink = '#1558be', '#526782', '#bf491e', '#06807e', '#122d4c'
    fig = plt.figure(figsize=(12,7.4),facecolor='white')
    fig.text(.055,.939,f"{data['front']['unit']}   /   STATIONARY LiDAR   /   15 DEC 2026",
             color=blue,weight='bold',size=10)
    fig.text(.055,.871,'Where the rear LiDAR view is interrupted',
             color=ink,weight='bold',size=21)
    fig.text(.055,.820,'Each view overlays the recorded scans. Purple shows the typical rear sector without a reading beyond 40 cm.',
             color=grey,size=11)
    colors = [teal, red, blue]
    labels = {'baseline':'Initial scene','front':'Box in front','rear':'Box behind','removed':'Box removed'}
    width=.90/len(paths)
    for i, (name,path) in enumerate(paths.items()):
        _, a, r, _ = read(path)
        center=.05+width*(i+.5)
        ax=fig.add_axes([center-width*.46,.244,width*.92,.493])
        ax.set_aspect('equal')
        ax.set_xlim(-.66,.66)
        ax.set_ylim(-1.04,1.04)
        ax.set_xticks([-.50,0,.50])
        ax.set_xticklabels(['Left','0','Right'])
        ax.set_yticks([-1,-.75,-.5,-.25,0,.25,.5,.75,1])
        ax.set_yticklabels(['−100','−75','−50','−25','0','25','50','75','100'])
        if i == 0:
            ax.set_ylabel('Distance along the robot axis (cm)',color=grey,size=10)
        ax.set_facecolor('#f6f9fc')
        ax.set_axisbelow(True)
        ax.grid(color='#d7e3ef',linewidth=.5)
        ax.tick_params(length=0,pad=4,colors=grey,labelsize=9)
        for sp in ax.spines.values():
            sp.set_visible(False)
        x=-r*np.sin(a)
        y=r*np.cos(a)
        # Use the sweep closest to the median rear arc, so both visible
        # edges come from a single real measurement.
        edges = []
        for sweep in r:
            deg = np.degrees(a[sweep>STOP])
            if deg.size:
                edges.append((360.-np.ptp(deg),90.+deg.max(),450.+deg.min()))
        if edges:
            arc,lo,hi = sorted(edges)[len(edges)//2]
            ax.add_patch(Wedge((0,0),1.28,lo,hi,color='#e7e1fb',zorder=.1))
            ax.text(0,-.82,f'{arc:.1f}°',ha='center',color='#6440aa',weight='bold',size=14)
        face=results['face']['axial_median_m']
        aligned=np.abs(np.degrees(a))<=10.
        k=(r>0)&(np.abs(y)<1.04)&(np.abs(x)<.66)
        for color,mask in zip(colors,[r>.4, r<=.4, aligned&(np.abs(y-face)<=.05)]):
            ax.scatter(x[k&mask],y[k&mask],s=2,linewidths=0,c=color,alpha=.27)
        ax.add_patch(Rectangle((-HALF_WIDTH,-HALF_LENGTH-LASER_X),2*HALF_WIDTH,
                               2*HALF_LENGTH,fill=False,edgecolor=ink,ls='--',linewidth=1))
        back = HALF_LENGTH + LASER_X
        for side in (-1, 1):
            corner = side*HALF_WIDTH
            ax.scatter(corner,-back,s=35,marker='s',c=ink,edgecolors='white',linewidth=.9,zorder=6)
        ax.text(0,-.615,'Rear corners',ha='center',color=ink,weight='bold',size=8.5)
        for side in (-1,1):
            ax.annotate('',xy=(side*HALF_WIDTH,-back-.02),xytext=(side*.066,-.55),
                        arrowprops=dict(color=ink,arrowstyle='->',lw=.8))
        ax.scatter(0,0,s=40,marker='^',c=ink,zorder=6)
        ax.set_title(labels[name],size=13,color=ink,weight='bold',pad=10)
        value=data[name]
        f=value['front']['measured_scans']
        b=value['rear']['three_beyond_40cm_scans']
        caption=f"Front surface at {face*100:.0f} cm    {f}/{len(r)} scans\nRear surface beyond 40 cm    {b}/{len(r)} scans"
        fig.text(center,.145,caption,ha='center',color=ink,size=11,linespacing=1.5)
    fig.text(.065,.077,'●   Within 40 cm',weight='bold',color=red)
    fig.text(.295,.077,'●   Beyond 40 cm',weight='bold',color=teal)
    fig.text(.535,.077,'●   Front surface',weight='bold',color=blue)
    fig.text(.753,.077,'- -   Nominal chassis',weight='bold',color=grey)
    fig.text(.065,.031,'Counts require at least three rays within ±10° of each axis. Rear box distance was unmeasured. Blank space is unknown.',
             color=grey,size=9)
    with output.open('xb') as stream:
        fig.savefig(stream,format='png',dpi=123)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','front','rear','removed'):
        parser.add_argument('--'+name,type=Path,required=name=='front')
    parser.add_argument('output',type=Path)
    args = vars(parser.parse_args())
    out = args.pop('output')
    paths = {k:v for k,v in args.items() if v}
    if not 2 <= len(paths) <= 3:
        parser.error('Use two or three placements')
    draw(paths,out)
