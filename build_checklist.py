import json, re

def f(cat, typ, w, q, fu, kw=(), pat=(), opts=None):
    d = {"category": cat, "input_type": typ, "weight": w, "question": q,
         "followup": fu, "keywords": list(kw), "patterns": list(pat)}
    if opts: d["options"] = opts
    return d

NUM_UNIT = r"\d+(?:[.,]\d+)?\s?(?:mm|cm|m|inch)\b"
F = {
 # --- basics ---
 "project_goal": f("basics","long_text",3,
   "What problem are you trying to solve, and what would a successful result look like?",
   "You wrote a goal, but what would you measure to know it worked?",
   ["need","want","build","create","goal","problem","improve","reduce","replace","redesign","develop","analyse","analyze","test"]),
 "product_scope": f("basics","long_text",3,
   "What is the product or machine this belongs to, and where is it used or sold?",
   "Which part of the product does this concern, a single component or the whole assembly?",
   ["machine","product","device","assembly","component","part","system","conveyor","robot","pump","valve","housing","enclosure","pcb","circuit board","electronics","purifier","bracket","frame","cabinet"]),
 "application_environment": f("basics","tickbox",2,
   "Where will it operate: indoors, outdoors, in a wet, dusty or chemical environment?",
   "You said 'harsh', so which conditions exactly: moisture, dust, chemicals, temperature?",
   ["indoor","outdoor","outside","factory","workshop","cleanroom","wet","dust","chemical","marine","food"],
   opts=["Indoor","Outdoor","Wet or washdown","Dusty","Chemical exposure","Cleanroom"]),
 "quantity": f("basics","short_text",2,
   "How many units or variants do you need, now and over the next year?",
   "Is that a one-off, a small series or series production?",
   ["unit","units","pieces","pcs","series","one-off","prototype","batch"],
   [r"\b\d+\s?(?:units?|pcs|pieces|parts)\b", r"\b\d+\s?x(?!\s*\d)\b", r"\bqty\b"]),
 "deadline": f("basics","short_text",2,
   "By when do you need the result, and is that date fixed or flexible?",
   "Which calendar date do you mean, and what happens if it slips?",
   ["deadline","by","until","weeks","months","before"],
   [r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b", r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}\b", r"\b\d+\s?(?:weeks?|months?|days?)\b", r"\bq[1-4]\s?\d{4}\b"]),
 # --- technical ---
 "material": f("technical","short_text",3,
   "Which material or material family are you thinking of, and why?",
   "You mentioned a material family, so is there a specific grade or alloy?",
   ["steel","aluminium","aluminum","stainless","titanium","plastic","pa12","abs","pla","petg","copper","brass","composite","carbon","cast iron"],
   [r"\bs\d{3}\b", r"\b(?:6061|7075|2024|5083|6082)\b", r"\b1\.\d{4}\b"]),
 "load": f("technical","long_text",3,
   "What forces, torques or pressures will it carry, and in which direction?",
   "Is that load static or does it change, and what is the maximum value?",
   ["load","force","torque","pressure","weight","kg","kn","newton","moment","stress","carry","lifting"],
   [r"\b\d+(?:[.,]\d+)?\s?(?:n|kn|nm|kg|bar|mpa)\b"]),
 "dimensions": f("technical","short_text",2,
   "What are the approximate dimensions, and is there a space it must fit into?",
   "Can you give at least length, width and height, or a drawing?",
   ["dimension","size","length","width","height","diameter","thickness","envelope","fit"],
   [r"\b\d+(?:[.,]\d+)?\s?x\s?\d+(?:[.,]\d+)?(?:\s?x\s?\d+(?:[.,]\d+)?)?(?:\s?(?:mm|cm|m|inch))?\b", NUM_UNIT]),
 "tolerances": f("technical","short_text",2,
   "Which dimensions are critical, and how tight must the tolerances be?",
   "Is 'precise' a general tolerance such as ISO 2768, or do specific features need tighter limits?",
   ["tolerance","it6","it7","it8","2768","fit","precision","accuracy","gd&t","flatness"],
   [r"±\s?\d", r"\bit\d{1,2}\b"]),
 "existing_cad": f("technical","tickbox",2,
   "Do you already have CAD models or drawings we should start from?",
   "In which format are they, and are they up to date with the real part?",
   ["cad","step","stp","iges","drawing","solidworks","catia","inventor","creo","dxf","model"],
   opts=["3D CAD (STEP)","2D drawings","Sketch only","Nothing yet"]),
 "surface_finish": f("technical","short_text",1,
   "Does the surface need a finish or coating, for example for corrosion or appearance?",
   "Which finish exactly: anodised, painted, galvanised, ground?",
   ["finish","coating","anodis","anodiz","paint","galvani","polish","powder","ra ","surface"]),
 "temperature_range": f("technical","short_text",2,
   "What temperature range will it see in operation and in storage?",
   "What are the minimum and maximum temperatures in °C?",
   ["temperature","°c","heat","cold","freezing","thermal","hot","degrees"],
   [r"-?\d+\s?°\s?c", r"\b\d+\s?degrees\b"]),
 "ip_rating": f("technical","tickbox",2,
   "Does it need protection against dust or water? Which level?",
   "Is that rating a requirement from a standard or a target you set?",
   ["ip65","ip66","ip67","ip54","ip rating","waterproof","dustproof","splash","sealed"],
   [r"\bip\s?\d{2}\b"], opts=["None","IP54","IP65","IP67","Other"]),
 "interfaces": f("technical","long_text",2,
   "What does it connect to: motors, flanges, rails, other parts? Are those interfaces fixed?",
   "Can you name the interface standard or share the mating part's drawing?",
   ["interface","mount","mounted","flange","connect","attach","bolt","screw","rail","motor","iso 9409","bore","hole pattern"]),
 # --- analysis / test specific ---
 "analysis_type": f("technical","tickbox",3,
   "What question should the simulation answer: strength, stiffness, vibration, heat?",
   "Linear or non-linear, static or dynamic? Which result would change your decision?",
   ["fea","simulation","stress","modal","vibration","thermal","buckling","fatigue","deflection","stiffness","resonance"],
   opts=["Static strength","Stiffness/deflection","Modal/vibration","Thermal","Fatigue","Other"]),
 "boundary_conditions": f("technical","long_text",2,
   "How is the part held in reality, and where do loads or heat enter?",
   "Is that support fixed, bolted or free to slide?",
   ["fixed","clamped","bolted","support","constraint","boundary","mounted on","held","supported"]),
 "acceptance_criteria": f("technical","long_text",3,
   "What numbers decide pass or fail, for example maximum stress, deflection or temperature?",
   "What is the exact limit, and where does it come from?",
   ["pass","fail","limit","criterion","criteria","safety factor","allowable","maximum","must not exceed","requirement"],
   [r"safety factor\s?(?:of\s?)?\d", r"\bsf\s?[>=]?\s?\d"]),
 "test_objective": f("technical","long_text",3,
   "What failure or requirement should the test prove or rule out?",
   "Which operating condition should the test reproduce?",
   ["test","validate","validation","verify","prove","qualification","endurance","lifetime","fatigue","tensile","shock","vibration test"]),
 "specimen_supply": f("technical","tickbox",2,
   "Who supplies the test specimens or samples, and how many?",
   "Are they final production parts or prototypes, and are they identical?",
   ["specimen","sample","samples","supplied by","we supply","you supply","coupons"],
   opts=["Customer supplies","We manufacture","Not sure"]),
 "weld_standard": f("technical","short_text",2,
   "Which welding process and quality standard apply to the joints?",
   "Is it ISO 5817 quality level B, C or D, or another standard?",
   ["iso 5817","iso 3834","en 1090","weld class","quality level","tig","mig","mag"]),
 # --- constraints / deliverables / commercial ---
 "standards": f("constraints","tickbox",2,
   "Which standards or regulations must the result comply with?",
   "Which specific standard and edition do you mean?",
   ["din","iso","iec","en ","ce","ul","ce marking","machinery directive","vdi","astm"],
   [r"\b(?:din|iso|iec|vdi|astm)\s?(?:en\s?)?\d+", r"\b2006/42/ec\b"],
   opts=["DIN","ISO","IEC","CE / Machinery Directive","Industry specific","None known"]),
 "deliverables": f("deliverables","tickbox",2,
   "What exactly should you receive at the end: a report, drawings, CAD, physical parts?",
   "Should the report include raw results or only conclusions?",
   ["report","drawings","cad files","parts","prototype","presentation","documentation","deliver","results"],
   opts=["Report","Drawings","CAD files","Physical parts","Test data","Presentation"]),
 "file_formats": f("deliverables","tickbox",1,
   "Which file formats do you need for CAD, drawings or data?",
   "Does your toolchain need a specific CAD version?",
   ["step","stl","pdf","dxf","iges","xlsx","csv","3mf"],
   opts=["STEP","STL","PDF","DXF","Native CAD"]),
 "budget": f("commercial","short_text",1,
   "Do you have a budget range in mind, even a rough one?",
   "Is that a hard cap or a target?",
   ["budget","eur","euro","€","cost","price","cap"],
   [r"€\s?\d+", r"\b\d+\s?(?:eur|euro|k€)\b"]),
 "nda": f("commercial","tickbox",1,
   "Do you need a confidentiality agreement before sharing details?",
   "Should we use your NDA template or ours?",
   ["nda","confidential","confidentiality","secret"],
   opts=["Yes, need NDA","No","Not sure"]),
}

def base(extra): return extra
SERVICES = {
 "mechanical_design": {"required":["project_goal","product_scope","material","load","dimensions","quantity","deadline"],
                       "recommended":["tolerances","existing_cad","interfaces","surface_finish","standards","budget"]},
 "fea_simulation": {"required":["project_goal","analysis_type","material","load","existing_cad","boundary_conditions","acceptance_criteria","deadline"],
                    "recommended":["temperature_range","standards","deliverables","budget"]},
 "prototyping": {"required":["project_goal","material","existing_cad","quantity","deadline"],
                 "recommended":["tolerances","surface_finish","file_formats","dimensions","budget"]},
 "testing_validation": {"required":["test_objective","standards","specimen_supply","acceptance_criteria","quantity","deadline"],
                        "recommended":["temperature_range","deliverables","load","budget"]},
 "documentation_compliance": {"required":["product_scope","standards","deliverables","application_environment","deadline"],
                              "recommended":["nda","budget","interfaces"]},
 "mixed": {"required":["project_goal","product_scope","material","load","existing_cad","quantity","deadline"],
           "recommended":["analysis_type","tolerances","standards","deliverables","budget"]},
}

# Conditional rules: if trigger (regex on free text) matches -> this field becomes required
RULES = [
 {"id":"R1","trigger":r"\bweld","require":"weld_standard","why":"Welded joints need a quality standard."},
 {"id":"R2","trigger":r"outdoor|outside|weather|rain|sun exposure","require":"temperature_range","why":"Outdoor use implies temperature extremes."},
 {"id":"R3","trigger":r"waterproof|dust|splash|washdown|\bip\s?\d{2}","require":"ip_rating","why":"Ingress protection needs a defined level."},
 {"id":"R4","trigger":r"motor|robot|flange|conveyor|mount","require":"interfaces","why":"Mounting needs interface details."},
 {"id":"R5","trigger":r"series|production|mass|volume","require":"tolerances","why":"Series parts need defined tolerances."},
 {"id":"R6","trigger":r"3d.?print|additive|stl","require":"file_formats","why":"Printing needs a printable file format."},
 {"id":"R7","trigger":r"\bce\b|machinery|safety|medical|food","require":"standards","why":"Regulated sectors need named standards."},
 {"id":"R8","trigger":r"vibration|resonance|shock","require":"boundary_conditions","why":"Dynamic behaviour depends on how the part is held."},
 {"id":"R9","trigger":r"confidential|secret|proprietary","require":"nda","why":"Confidential content needs an NDA decision."},
 {"id":"R10","trigger":r"hot|heat|cooling|thermal","require":"temperature_range","why":"Thermal topics need a temperature range."},
]

# Vague words: trigger a clarifying question even when a field looks filled
AMBIGUOUS = {
 "strong":"What load or safety factor would 'strong' mean for you?",
 "lightweight":"What weight target in kg, and compared to what?",
 "cheap":"What price would you consider cheap, per unit or in total?",
 "asap":"Which calendar date do you mean by ASAP?",
 "soon":"Which date counts as soon for you?",
 "durable":"How many years or load cycles should it last?",
 "small":"Which dimensions count as small here?",
 "large":"Which dimensions count as large here?",
 "high quality":"Which measurable quality criteria matter: tolerance, finish, lifetime?",
 "standard":"Which standard exactly, and which edition?",
 "as usual":"Could you describe what usual means, as we may not know your past setup?",
 "robust":"Robust against which conditions: impact, temperature, corrosion?",
}

C = {"version":2,"description_min_words":8,
     "out_of_scope_keywords":["website","logo","marketing","seo","app store","accounting","legal advice","tax","recruiting","social media"],
     "similarity_thresholds":{"confident":0.45,"partial":0.20},
     "max_questions_per_round":4,
     "fields":F,"services":SERVICES,"conditional_rules":RULES,"ambiguous_terms":AMBIGUOUS}
json.dump(C,open("data/checklist.json","w"),indent=2,ensure_ascii=False)

# --- validation ---
for s,d in SERVICES.items():
    for k in d["required"]+d["recommended"]: assert k in F,(s,k)
    assert not set(d["required"])&set(d["recommended"]),s
for r in RULES:
    assert r["require"] in F, r; re.compile(r["trigger"])
for k,v in F.items():
    for p in v["patterns"]: re.compile(p)
    if v["input_type"]=="tickbox": assert v.get("options"),k
print("OK fields:",len(F),"| rules:",len(RULES),"| ambiguous terms:",len(AMBIGUOUS))
from collections import Counter
print(Counter(v["input_type"] for v in F.values()))
print({s:(len(d["required"]),len(d["recommended"])) for s,d in SERVICES.items()})
