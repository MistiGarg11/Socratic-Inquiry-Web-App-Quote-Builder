import json
RATE = 105  # EUR/h. ~EUR 840/day; public benchmarks: avg freelance technical consultant ~EUR 834/day (8 h/day), range EUR 800-1,100/day
Q = [
("Q001","mechanical_design","Steel mounting bracket for conveyor motor, redesign for weight reduction",
 ["bracket","steel","cad","weight","conveyor"],
 [("Requirements workshop",6),("Concept sketches",10),("3D CAD modelling",24),("Drawing package (DIN ISO 128)",10),("Design review",4)],
 ["Material: S235 steel","Max 2 revision rounds"]),
("Q002","mechanical_design","Aluminium housing for sensor module, IP65, small series",
 ["housing","aluminium","ip65","sensor","enclosure"],
 [("Requirements workshop",6),("Concept design",12),("3D CAD modelling",30),("Sealing and tolerance check",12),("Drawing package",12),("Design review",4)],
 ["IP65 verified by calculation only, not tested"]),
("Q003","mechanical_design","Gripper redesign for packaging robot, lightweight plastic and aluminium",
 ["gripper","robot","packaging","lightweight","cad"],
 [("Requirements workshop",8),("Concept variants",16),("3D CAD modelling",40),("Kinematic check",14),("Drawing package",14),("Design review",6)],
 ["Robot interface per customer ISO 9409 flange"]),
("Q004","fea_simulation","Static stress analysis of welded steel frame under machine load",
 ["fea","stress","steel","frame","static","welded"],
 [("Load case definition",8),("Geometry cleanup",10),("Meshing",12),("Solver runs",14),("Result evaluation",14),("Report",12)],
 ["Linear static only","Loads supplied by customer"]),
("Q005","fea_simulation","Modal and vibration analysis of motor mount to avoid resonance",
 ["fea","vibration","modal","resonance","motor"],
 [("Boundary condition definition",6),("Model preparation",12),("Modal solver runs",12),("Harmonic response",16),("Evaluation and recommendations",12),("Report",10)],
 ["Excitation frequencies from customer"]),
("Q006","fea_simulation","Thermal analysis of electronics enclosure, steady state",
 ["fea","thermal","heat","electronics","enclosure"],
 [("Heat source definition",6),("Model preparation",10),("Thermal solver runs",12),("Optimisation suggestions",10),("Report",8)],
 ["Steady state only, no transient"]),
("Q007","prototyping","3D-printed functional prototype of pump housing, 5 units",
 ["prototype","3d print","pump","housing","plastic"],
 [("Print-readiness review",6),("Print setup",8),("Printing (5 units)",16),("Post-processing",14),("Fit check and delivery",6)],
 ["Material: PA12 nylon","Customer supplies CAD"]),
("Q008","prototyping","CNC-machined aluminium prototype of valve block, 2 units",
 ["prototype","cnc","aluminium","valve","machined"],
 [("Manufacturability review",8),("CAM programming",14),("Machining (2 units)",20),("Inspection",8),("Delivery",4)],
 ["Tolerance IT7","Material cost billed separately"]),
("Q009","testing_validation","Tensile and fatigue test plan and execution for welded joints",
 ["test","tensile","fatigue","weld","validation"],
 [("Test plan",12),("Specimen preparation",14),("Test execution",30),("Data analysis",16),("Test report",14)],
 ["Per ISO 6892-1 and ISO 12107","Specimens supplied by customer"]),
("Q010","testing_validation","Vibration and shock test campaign for control cabinet",
 ["test","vibration","shock","cabinet","iec"],
 [("Test plan",10),("Fixture design",14),("Test execution",24),("Evaluation",12),("Test report",12)],
 ["Per IEC 60068-2 series","External lab hours billed separately"]),
("Q011","documentation_compliance","CE technical file and risk assessment for packaging machine",
 ["ce","risk assessment","machinery directive","documentation","compliance"],
 [("Requirements review",8),("Risk assessment",24),("Standards mapping",16),("Technical file",30),("Final review",8)],
 ["Per Machinery Directive 2006/42/EC","No notified body fees"]),
("Q012","mixed","End-to-end development of small sensor holder: design, FEA check, 3D-printed prototypes",
 ["design","fea","prototype","sensor","holder","3d print"],
 [("Requirements workshop",6),("3D CAD modelling",20),("Static FEA check",14),("Prototype printing (3 units)",14),("Fit check and report",10)],
 ["Combines design, simulation and prototyping"]),
]
quotes=[]
for qid,st,desc,tags,tasks,assum in Q:
    h=sum(t[1] for t in tasks)
    quotes.append({"id":qid,"service_type":st,"description":desc,"scope_tags":tags,
      "tasks":[{"name":n,"hours":x} for n,x in tasks],
      "total_hours":h,"rate_eur_per_hour":RATE,"total_price_eur":h*RATE,"assumptions":assum})
json.dump({"note":"All quotes are synthetic.","quotes":quotes},open("data/quotes.json","w"),indent=2)

for q in quotes: assert q["total_price_eur"]==q["total_hours"]*RATE
assert len(quotes)==12 and len({q["id"] for q in quotes})==12
print("OK", len(quotes), "quotes at", RATE, "EUR/h")
print([(q["id"],q["total_hours"],q["total_price_eur"]) for q in quotes])
