import test from 'node:test';
import assert from 'node:assert/strict';
import {z} from 'zod';
import {buildJudgeRequest,compareNumeric,JUDGE_FREE_MODEL,JUDGE_PROTOCOL_VERSION,judgeInputSchema,judgeVerdictSchema,parseJudgeResponse,sha256,validateJudgeVerdict} from '../lib/semantic-judge';

const ref={docId:'filing',page:2};
async function packet(){return {protocol:'product_reference_free' as const,question:'What is revenue?',requirements:[{id:'r1',text:'Report revenue.'}],claims:[{id:'c1',text:'Revenue is 10 crore.',citations:[ref]}],evidence:[{...ref,content:'Revenue: INR 10 crore',documentSha256:'a'.repeat(64),textSha256:await sha256('Revenue: INR 10 crore')}]};}
const verdict=()=>({requirements:[{id:'r1',completion:'answered'}],claims:[{id:'c1',correctness:'correct',evidence:'supported',citation:'complete',uncertainty:'not_applicable',rationale:'The supplied table reports the same value, scope and unit.',evidenceRefs:[ref]}],reviewNeeded:false,reviewReasons:[]});
const response=(content:string)=>({model:JUDGE_FREE_MODEL,choices:[{finish_reason:'stop',message:{role:'assistant',content}}]});

test('judge packet rejects model identity, status, annotations and product reference leaks',async()=>{
 const p=await packet();for(const field of ['model','provider','ownerId','expected','reviews','reasoning','rawTrace'])assert.throws(()=>judgeInputSchema.parse({...p,[field]:'leak'}));
 for(const field of ['status','confidence','review'])assert.throws(()=>judgeInputSchema.parse({...p,claims:[{...p.claims[0],[field]:'supported'}]}));
 assert.throws(()=>judgeInputSchema.parse({...p,reference:{text:'Expected answer',citations:[ref]}}));
 assert.throws(()=>judgeInputSchema.parse({...p,protocol:'benchmark_reference_assisted'}));
 assert.equal(judgeInputSchema.parse({...p,protocol:'benchmark_reference_assisted',reference:{text:'Reference evidence',citations:[ref]}}).protocol,'benchmark_reference_assisted');
});
test('judge packet and response require unique exact target IDs and inspected references',async()=>{
 const p=await packet();assert.throws(()=>judgeInputSchema.parse({...p,claims:[...p.claims,...p.claims]}));
 assert.throws(()=>judgeInputSchema.parse({...p,evidence:[...p.evidence,...p.evidence]}));
 for(const update of [{requirements:[]},{requirements:[{id:'other',completion:'answered'}]},{claims:[...verdict().claims,...verdict().claims]},{claims:[{...verdict().claims[0],evidenceRefs:[{docId:'invented',page:1}]}]},{claims:[{...verdict().claims[0],evidenceRefs:[]}]}])assert.throws(()=>validateJudgeVerdict({...verdict(),...update},p));
 assert.equal(validateJudgeVerdict(verdict(),p).claims[0].correctness,'correct');
});
test('candidate citation presence and availability constrain citation verdicts',async()=>{
 const p=await packet();
 const candidate=(citations:typeof ref[])=>({...p,claims:[{...p.claims[0],citations}]});
 const rating=(citation:string,evidenceRefs=[ref])=>({...verdict(),claims:[{...verdict().claims[0],citation,evidenceRefs}],
  reviewNeeded:true,reviewReasons:['Check the citation route.']});
 const unavailable={docId:'filing',page:5}, extra={docId:'filing',page:3};
 const more={...candidate([ref,extra]),evidence:[...p.evidence,{...p.evidence[0],...extra}]};
 assert.equal(validateJudgeVerdict(rating('missing'),candidate([])).claims[0].citation,'missing');
 assert.throws(()=>validateJudgeVerdict(rating('complete'),candidate([])),/Missing citation/);
 assert.throws(()=>validateJudgeVerdict(rating('missing'),p),/Missing citation/);
 assert.throws(()=>validateJudgeVerdict(rating('complete'),candidate([ref,unavailable])),/uninspected/);
 assert.throws(()=>validateJudgeVerdict(rating('irrelevant_extra'),p),/distinct inspected/);
 assert.throws(()=>validateJudgeVerdict(rating('irrelevant_extra'),candidate([ref,ref])),/distinct inspected/);
 assert.throws(()=>validateJudgeVerdict(rating('irrelevant_extra'),candidate([ref,unavailable])),/inspected/);
 assert.equal(validateJudgeVerdict(rating('irrelevant_extra'),more).claims[0].citation,'irrelevant_extra');
 assert.throws(()=>validateJudgeVerdict(rating('unadjudicated_extra'),p),/unavailable citation/);
 assert.throws(()=>validateJudgeVerdict(rating('unadjudicated_extra'),candidate([unavailable])),/inspected base/);
 const partlyVisible=candidate([ref,unavailable]);
 assert.equal(validateJudgeVerdict(rating('unadjudicated_extra'),partlyVisible).claims[0].citation,'unadjudicated_extra');
 assert.equal(validateJudgeVerdict(rating('insufficient'),candidate([unavailable])).claims[0].citation,'insufficient');
 assert.throws(()=>validateJudgeVerdict({...rating('unadjudicated_extra'),reviewNeeded:false},partlyVisible),/suppress review/);
 assert.throws(()=>validateJudgeVerdict({...verdict(),requirements:[{id:'r1',completion:'not_determinable'}]},p),/suppress review/);
});
test('plain JSON transport embeds the exact schema, sends verified images and pins the free model',async()=>{
 const p=await packet(),bytes=new Uint8Array([82,73,70,70,1,2,3]);p.evidence[0]={...p.evidence[0],imageSha256:await sha256(bytes)} as any;
 await assert.rejects(()=>buildJudgeRequest(p),/missing/);
 await assert.rejects(()=>buildJudgeRequest(p,new Map([['filing:2',new Uint8Array([0])]])),/hash/);
 const {request}=await buildJudgeRequest(p,new Map([['filing:2',bytes]]));
 assert.equal(JUDGE_PROTOCOL_VERSION,'evidence-judge-0.2.0');
 assert.equal(request.model,JUDGE_FREE_MODEL);assert.equal(request.reasoning_effort,'high');
 assert.equal(request.separate_reasoning,true); assert.equal(request.max_tokens,12000);assert.equal(request.temperature,1);
 for(const key of ['tools','tool_choice','response_format'])assert.equal(Object.hasOwn(request,key),false);
 assert.ok(String(request.messages[0].content).includes(JSON.stringify(z.toJSONSchema(judgeVerdictSchema))));
 assert.match(JSON.stringify(request.messages[1]),/data:image\/webp;base64/);
 await assert.rejects(()=>buildJudgeRequest({...p,evidence:[{...p.evidence[0],content:'Changed text'}]},new Map([['filing:2',bytes]])),/text hash/);
});
test('only the entire public JSON object from a completed assistant message is parsed',async()=>{
 const p=await packet(),serialized=JSON.stringify(verdict());
 const valid=response(' \n'+serialized+'\t ');
 const message=valid.choices[0].message;
 Object.defineProperty(message,'reasoning_content',{get(){throw new Error('Private reasoning accessed.');}});
 assert.deepEqual(parseJudgeResponse(valid,p),verdict());
 for(const content of ['Here you go: '+serialized,'```json\n'+serialized+'\n```',serialized+' trailing',serialized+serialized,
  'submit_review<|content_invoke_tool_json|>'+serialized,JSON.stringify({name:'submit_review',args:verdict()}),
  serialized.slice(0,-1),'null','[]','true','"scalar"',' ',JSON.stringify({...verdict(),unexpected:1}),'€'.repeat(34000)]){
  assert.throws(()=>parseJudgeResponse(response(content),p));
 }
 for(const finish_reason of ['tool_calls','length','content_filter',null,undefined]){
  const b=response(serialized);assert.throws(()=>parseJudgeResponse({...b,choices:[{...b.choices[0],finish_reason}]},p));
 }
 const b=response(serialized);
 for(const change of [{role:'user'},{refusal:'declined'},{tool_calls:[{type:'function'}]},{tool_calls:'invalid'},
   {function_call:{name:'submit_review'}},{content:null},{content:[{type:'text',text:serialized}]}]){
  assert.throws(()=>parseJudgeResponse({...b,choices:[{...b.choices[0],message:{...b.choices[0].message,...change}}]},p));
 }
 assert.throws(()=>parseJudgeResponse({...b,model:'different-model'},p));
 assert.throws(()=>parseJudgeResponse({...b,choices:[...b.choices,...b.choices]},p));
 assert.throws(()=>parseJudgeResponse(response(JSON.stringify({...verdict(),requirements:[]})),p));
});
test('deterministic numeric checks convert declared units and distinguish rates from percentage-point changes',()=>{
 assert.equal(compareNumeric({value:100,unit:'INR_million'},{value:10,unit:'INR_crore'},{absolute:0,relative:0}).status,'match');
 assert.equal(compareNumeric({value:245,unit:'basis_points'},{value:2.45,unit:'percentage_points'},{absolute:1e-12,relative:0}).status,'match');
 assert.equal(compareNumeric({value:2.45,unit:'percent'},{value:2.45,unit:'percentage_points'},{absolute:0,relative:0}).status,'incompatible_unit');
 assert.equal(compareNumeric({value:10,unit:'USD'},{value:10,unit:'INR'},{absolute:100,relative:1}).status,'incompatible_unit');
 assert.equal(compareNumeric({value:10,unit:'toString'},{value:10,unit:'INR'},{absolute:0,relative:0}).status,'incompatible_unit');
 assert.equal(compareNumeric({value:10.1,unit:'INR_crore'},{value:10,unit:'INR_crore'},{absolute:0.05,relative:0}).status,'mismatch');
 const edge=compareNumeric({value:1.01,unit:'ratio'},{value:1,unit:'ratio'},{absolute:0.01,relative:0});
 assert.equal(edge.status,'match');assert.equal(edge.difference,0.01);assert.equal(edge.differenceExact,'0.01');assert.equal(edge.allowedExact,'0.01');
 const small=compareNumeric({value:1e-300,unit:'basis_points'},{value:0,unit:'percentage_points'},{absolute:0,relative:0});
 assert.equal(small.status,'mismatch');assert.equal(small.difference,1e-302);assert.equal(small.differenceExact,'0.'+'0'.repeat(301)+'1');
 const negative=compareNumeric({value:-0.88,unit:'INR_billion'},{value:-88,unit:'INR_crore'},{absolute:0,relative:0});
 assert.equal(negative.normalizedExact,'-88');assert.equal(negative.differenceExact,'0');
 assert.equal(compareNumeric({value:1.0100000001,unit:'ratio'},{value:1,unit:'ratio'},{absolute:0.01,relative:0}).status,'mismatch');
 assert.equal(compareNumeric({value:1000000000000000.2,unit:'INR'},{value:1000000000000000,unit:'INR'},{absolute:0,relative:0}).status,'mismatch');
 assert.throws(()=>compareNumeric({value:Infinity,unit:'INR'},{value:10,unit:'INR'},{absolute:0,relative:0}));
 assert.throws(()=>compareNumeric({value:1,unit:'INR'},{value:10,unit:'INR'},{absolute:-1,relative:0}));
});
