/** Graph View's two built-in samples, written for Retis, so the view is never empty: a small team with its projects
 * and skills, and a few agents with the pulses they offer and call. Each is the graph kit's shape
 * ({directed, nodes, relationships}). */
const node=(id,labels,properties)=>({id,labels,properties});
const rel=(id,type,source,target,properties={})=>({id,type,source,target,properties});

function people(){
 const nodes=[
  node('p1',['Person'],{name:'Ada',role:'Engineer',joined:2021}),node('p2',['Person'],{name:'Ben',role:'Designer',joined:2022}),
  node('p3',['Person'],{name:'Chloe',role:'Engineer',joined:2019}),node('p4',['Person'],{name:'Dev',role:'Analyst',joined:2023}),
  node('p5',['Person'],{name:'Elena',role:'Lead',joined:2018}),node('p6',['Person'],{name:'Farid',role:'Engineer',joined:2024}),
  node('p7',['Person'],{name:'Grace',role:'Researcher',joined:2020}),node('p8',['Person'],{name:'Hiro',role:'Analyst',joined:2022}),
  node('j1',['Project'],{name:'Atlas',status:'live',started:'2024-03-01'}),node('j2',['Project'],{name:'Beacon',status:'building',started:'2025-06-15'}),
  node('j3',['Project'],{name:'Comet',status:'planned',started:'2026-01-10'}),
  node('s1',['Skill'],{name:'Python'}),node('s2',['Skill'],{name:'Rust'}),node('s3',['Skill'],{name:'Design'}),
  node('s4',['Skill'],{name:'Statistics'}),node('s5',['Skill'],{name:'Graphs'}),
  node('t1',['Team'],{name:'Platform'}),node('t2',['Team'],{name:'Research'}),
 ];
 const relationships=[
  rel('r1','MEMBER_OF','p1','t1'),rel('r2','MEMBER_OF','p3','t1'),rel('r3','MEMBER_OF','p6','t1'),rel('r4','MEMBER_OF','p5','t1'),
  rel('r5','MEMBER_OF','p7','t2'),rel('r6','MEMBER_OF','p4','t2'),rel('r7','MEMBER_OF','p8','t2'),rel('r8','MEMBER_OF','p2','t1'),
  rel('r9','LEADS','p5','j1'),rel('r10','LEADS','p7','j3'),rel('r11','LEADS','p3','j2'),
  rel('r12','WORKS_ON','p1','j1',{hours:24}),rel('r13','WORKS_ON','p2','j1',{hours:12}),rel('r14','WORKS_ON','p3','j2',{hours:30}),
  rel('r15','WORKS_ON','p6','j2',{hours:36}),rel('r16','WORKS_ON','p4','j3',{hours:16}),rel('r17','WORKS_ON','p8','j3',{hours:20}),
  rel('r18','WORKS_ON','p2','j2',{hours:8}),
  rel('r19','DEPENDS_ON','j2','j1'),rel('r20','DEPENDS_ON','j3','j2'),
  rel('r21','HAS_SKILL','p1','s1',{level:4}),rel('r22','HAS_SKILL','p1','s5',{level:3}),rel('r23','HAS_SKILL','p3','s2',{level:5}),
  rel('r24','HAS_SKILL','p6','s2',{level:3}),rel('r25','HAS_SKILL','p2','s3',{level:5}),rel('r26','HAS_SKILL','p4','s4',{level:4}),
  rel('r27','HAS_SKILL','p7','s5',{level:5}),rel('r28','HAS_SKILL','p7','s4',{level:4}),rel('r29','HAS_SKILL','p8','s1',{level:3}),
  rel('r30','HAS_SKILL','p5','s1',{level:4}),
  rel('r31','KNOWS','p1','p3',{since:2021}),rel('r32','KNOWS','p3','p5',{since:2019}),rel('r33','KNOWS','p7','p4',{since:2023}),
  rel('r34','KNOWS','p2','p1',{since:2022}),rel('r35','KNOWS','p8','p4',{since:2023}),rel('r36','KNOWS','p5','p7',{since:2020}),
 ];
 return {directed:true,nodes,relationships};
}

function agents(){
 const nodes=[
  node('a1',['Agent','Registry'],{name:'Plaza',runs:'site'}),node('a2',['Agent','Container'],{name:'Terminal',runs:'this computer'}),
  node('a3',['Agent','Consultant'],{name:'Data Consultant',runs:'site'}),node('a4',['Agent','Local'],{name:'Local AssetStorage',runs:'this computer'}),
  node('a5',['Agent','Local'],{name:'Local LLM',runs:'this computer'}),node('a6',['Agent'],{name:'Calculator',runs:'site'}),
  node('a7',['Agent','Source'],{name:'Price source',runs:'site'}),
  node('u1',['Pulse'],{name:'data_fetch',effect:'read'}),node('u2',['Pulse'],{name:'asset_put',effect:'write'}),
  node('u3',['Pulse'],{name:'asset_graph_query',effect:'read'}),node('u4',['Pulse'],{name:'llm_chat',effect:'read'}),
  node('u5',['Pulse'],{name:'calculate',effect:'read'}),node('u6',['Pulse'],{name:'data_spec',effect:'read'}),
  node('m1',['Model'],{name:'price_bars'}),node('m2',['Model'],{name:'quote'}),
 ];
 const relationships=[
  rel('e1','REGISTERS_WITH','a3','a1'),rel('e2','REGISTERS_WITH','a6','a1'),rel('e3','REGISTERS_WITH','a7','a1'),
  rel('e4','SIGNS_IN','a2','a1'),
  rel('e5','OFFERS','a7','u1'),rel('e6','OFFERS','a7','u6'),rel('e7','OFFERS','a4','u2'),rel('e8','OFFERS','a4','u3'),
  rel('e9','OFFERS','a5','u4'),rel('e10','OFFERS','a6','u5'),
  rel('e11','CALLS','a2','u1',{for:'charts'}),rel('e12','CALLS','a2','u2',{for:'saving'}),rel('e13','CALLS','a2','u4',{for:'chat'}),
  rel('e14','CALLS','a2','u5',{for:'indicators'}),rel('e15','CALLS','a3','u6',{for:'mappings'}),
  rel('e16','GIVES','u1','m1'),rel('e17','GIVES','u1','m2'),rel('e18','MAPS','a3','m1'),rel('e19','MAPS','a3','m2'),
 ];
 return {directed:true,nodes,relationships};
}

export const SAMPLES={people,agents};
export const SAMPLE_IDS=Object.keys(SAMPLES);
