/** A force-directed layout for the graph kit (plan: docs/plans/graph-view.md), after d3-force's model: nodes repel one
 * another (Barnes-Hut, so a thousand nodes stay quick inside the confined frame's QuickJS), relationships pull their
 * ends to a distance, overlapping nodes push apart, and a gentle pull keeps separate parts near the middle. A pinned
 * node stays where it was put. It cools as alpha falls, and stops below ALPHA_MIN until something warms it again.
 * No DOM, no imports.
 */
export const ALPHA_MIN=0.004;
const ALPHA_DECAY=1-Math.pow(ALPHA_MIN,1/260);
const VELOCITY_DECAY=0.42;
const THETA2=0.81;

export class ForceLayout{
 constructor({distance=70,charge=-520,gravity=0.03,padding=10,random=Math.random}={}){
  this.distance=distance;this.charge=charge;this.gravity=gravity;this.padding=padding;this.random=random;
  this.points=new Map();this.edges=[];this.alpha=1;this.target=0;
 }
 /** The nodes ({id, r, at}) and links ({source, target}) to lay out. A node already placed keeps its place; a new one
 * starts where the file put it, else beside a placed neighbour, else on a spiral around the middle. */
 set(nodes,links){
  const next=new Map(),neighbours=new Map();
  for(const link of links){
   if(!neighbours.has(link.source))neighbours.set(link.source,[]);if(!neighbours.has(link.target))neighbours.set(link.target,[]);
   neighbours.get(link.source).push(link.target);neighbours.get(link.target).push(link.source);
  }
  let placed=0,fresh=[];
  for(const node of nodes){
   const old=this.points.get(node.id);
   if(old){old.r=node.r;next.set(node.id,old);placed+=1;continue;}
   const point={id:node.id,r:node.r,x:NaN,y:NaN,vx:0,vy:0,fixed:false};
   next.set(node.id,point);fresh.push([point,node]);
  }
  const scaled=this.scaleOf(fresh.map(([,node])=>node.at).filter(Boolean));
  fresh.forEach(([point,node],index)=>{
   if(node.at&&scaled){point.x=(node.at.x-scaled.cx)*scaled.k;point.y=(node.at.y-scaled.cy)*scaled.k;return;}
   const anchor=(neighbours.get(node.id)||[]).map(id=>next.get(id)).find(other=>other&&Number.isFinite(other.x));
   if(anchor){const angle=this.random()*Math.PI*2,gap=this.distance+anchor.r+point.r;point.x=anchor.x+Math.cos(angle)*gap;point.y=anchor.y+Math.sin(angle)*gap;return;}
   const turn=Math.PI*(3-Math.sqrt(5)),radius=this.distance*0.5*Math.sqrt(0.5+index+placed);
   point.x=radius*Math.cos((index+placed)*turn);point.y=radius*Math.sin((index+placed)*turn);
  });
  for(const point of next.values())if(!Number.isFinite(point.x)){point.x=(this.random()-0.5)*this.distance;point.y=(this.random()-0.5)*this.distance;}
  this.points=next;
  const degree=new Map();
  for(const link of links)if(next.has(link.source)&&next.has(link.target)){degree.set(link.source,(degree.get(link.source)||0)+1);degree.set(link.target,(degree.get(link.target)||0)+1);}
  this.edges=links.filter(link=>next.has(link.source)&&next.has(link.target)&&link.source!==link.target).map(link=>{
   const source=next.get(link.source),target=next.get(link.target);
   const count=Math.min(degree.get(link.source)||1,degree.get(link.target)||1);
   return {source,target,strength:1/count,bias:(degree.get(link.source)||1)/((degree.get(link.source)||1)+(degree.get(link.target)||1))};
  });
  if(fresh.length)this.alpha=Math.max(this.alpha,fresh.length===nodes.length?1:0.5);
 }
 // Positions a file gave, scaled to the layout's own spacing.
 scaleOf(positions){
  if(positions.length<2)return null;
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
  for(const at of positions){minX=Math.min(minX,at.x);minY=Math.min(minY,at.y);maxX=Math.max(maxX,at.x);maxY=Math.max(maxY,at.y);}
  const span=Math.max(maxX-minX,maxY-minY);if(!(span>0))return null;
  return {cx:(minX+maxX)/2,cy:(minY+maxY)/2,k:Math.sqrt(positions.length)*this.distance*1.4/span};
 }
 get running(){return this.alpha>=ALPHA_MIN||this.target>0;}
 heat(alpha=0.6){this.alpha=Math.max(this.alpha,alpha);}
 hold(on){this.target=on?0.25:0;if(on)this.alpha=Math.max(this.alpha,0.25);}
 pin(id,x,y){const point=this.points.get(id);if(!point)return;point.fixed=true;if(Number.isFinite(x)){point.x=x;point.y=y;}point.vx=0;point.vy=0;}
 unpin(id){const point=this.points.get(id);if(point)point.fixed=false;}
 point(id){return this.points.get(id)||null;}
 /** One step; returns alpha. */
 tick(){
  this.alpha+=(this.target-this.alpha)*ALPHA_DECAY;
  const alpha=this.alpha,points=[...this.points.values()];
  if(!points.length)return alpha;
  // Relationships pull their ends to a distance.
  for(const edge of this.edges){
   const {source,target}=edge;
   let dx=target.x+target.vx-source.x-source.vx||jitter(this.random),dy=target.y+target.vy-source.y-source.vy||jitter(this.random);
   let length=Math.sqrt(dx*dx+dy*dy);
   const rest=this.distance+source.r+target.r;
   length=(length-rest)/length*alpha*edge.strength;dx*=length;dy*=length;
   target.vx-=dx*edge.bias;target.vy-=dy*edge.bias;source.vx+=dx*(1-edge.bias);source.vy+=dy*(1-edge.bias);
  }
  // Every node repels every other, far ones as one mass (Barnes-Hut), and near ones never overlap.
  const tree=quadtree(points);
  for(const point of points)repel(tree,point,this.charge*alpha,this.padding,this.random);
  for(const point of points){
   if(point.fixed){point.vx=0;point.vy=0;continue;}
   point.vx-=point.x*this.gravity*alpha;point.vy-=point.y*this.gravity*alpha;
   point.vx*=1-VELOCITY_DECAY;point.vy*=1-VELOCITY_DECAY;
   const speed=Math.sqrt(point.vx*point.vx+point.vy*point.vy);if(speed>60){point.vx*=60/speed;point.vy*=60/speed;}
   point.x+=point.vx;point.y+=point.vy;
  }
  return this.alpha;
 }
 /** Run without drawing until settled or `budget` milliseconds pass. */
 settle(budget=200,now=()=>Date.now()){const until=now()+budget;let ticks=0;while(this.running&&now()<until){this.tick();ticks+=1;}return ticks;}
 bounds(ids){
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
  for(const point of ids?ids.map(id=>this.points.get(id)).filter(Boolean):this.points.values()){minX=Math.min(minX,point.x-point.r);minY=Math.min(minY,point.y-point.r);maxX=Math.max(maxX,point.x+point.r);maxY=Math.max(maxY,point.y+point.r);}
  return Number.isFinite(minX)?{x:minX,y:minY,width:maxX-minX,height:maxY-minY}:null;
 }
}
function jitter(random){return (random()-0.5)*1e-6;}
function quadtree(points){
 let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
 for(const p of points){if(p.x<minX)minX=p.x;if(p.y<minY)minY=p.y;if(p.x>maxX)maxX=p.x;if(p.y>maxY)maxY=p.y;}
 const size=Math.max(maxX-minX,maxY-minY,1)+1;
 const root=cell(minX,minY,size);
 for(const p of points)insert(root,p,0);
 total(root);
 return root;
}
function cell(x,y,size){return {x,y,size,children:null,point:null,more:null,mass:0,cx:0,cy:0,r:0};}
function insert(node,p,depth){
 if(!node.children&&!node.point&&!node.more){node.point=p;return;}
 if(!node.children){
  if(depth>24||node.size<1e-3){(node.more||(node.more=[])).push(p);return;}
  const old=node.point;node.point=null;node.children=[null,null,null,null];
  if(old)place(node,old,depth);
 }
 place(node,p,depth);
}
function place(node,p,depth){
 const half=node.size/2,right=p.x>=node.x+half?1:0,down=p.y>=node.y+half?1:0,index=down*2+right;
 if(!node.children[index])node.children[index]=cell(node.x+right*half,node.y+down*half,half);
 insert(node.children[index],p,depth+1);
}
function total(node){
 let mass=0,cx=0,cy=0,r=0;
 const add=p=>{mass+=1;cx+=p.x;cy+=p.y;if(p.r>r)r=p.r;};
 if(node.point)add(node.point);
 if(node.more)for(const p of node.more)add(p);
 if(node.children)for(const child of node.children)if(child){total(child);mass+=child.mass;cx+=child.cx*child.mass;cy+=child.cy*child.mass;if(child.r>r)r=child.r;}
 node.mass=mass;node.cx=mass?cx/mass:0;node.cy=mass?cy/mass:0;node.r=r;
}
function repel(node,p,strength,padding,random){
 if(!node||!node.mass)return;
 const dx=node.cx-p.x,dy=node.cy-p.y,d2=dx*dx+dy*dy;
 // Far enough to count as one mass.
 if(node.children&&node.size*node.size<THETA2*d2&&d2>(p.r+node.r+padding)**2){
  const force=strength*node.mass/Math.max(d2,1);p.vx+=dx*force;p.vy+=dy*force;return;
 }
 if(node.children){for(const child of node.children)repel(child,p,strength,padding,random);return;}
 for(const other of node.point?[node.point,...(node.more||[])]:(node.more||[])){
  if(other===p)continue;
  let x=other.x-p.x,y=other.y-p.y;if(!x&&!y){x=jitter(random)*1e6;y=jitter(random)*1e6;}
  const l2=x*x+y*y,l=Math.sqrt(l2),gap=p.r+other.r+padding;
  const force=strength/Math.max(l2,1);p.vx+=x*force;p.vy+=y*force;
  if(l<gap){const push=(gap-l)/l*0.5;p.vx-=x*push;p.vy-=y*push;}
 }
}
