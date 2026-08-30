import sqlite3,json,heapq,os,sys,re,time
from datetime import datetime,timedelta
from collections import deque,defaultdict
DB="project_manager.db"
DATE="%Y-%m-%d %H:%M:%S"
class ProjectManager:
 def __init__(self):
  self.db=sqlite3.connect(DB)
  self.db.row_factory=sqlite3.Row
  self.setup()
 def setup(self):
  self.db.executescript("CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,goal TEXT NOT NULL,created_at TEXT NOT NULL,status TEXT NOT NULL);CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,description TEXT,priority INTEGER NOT NULL,deadline TEXT,estimate_hours REAL NOT NULL,status TEXT NOT NULL,progress INTEGER NOT NULL,dependencies TEXT NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id));")
  self.db.commit()
 def now(self):
  return datetime.now()
 def fmt(self,d):
  return d.strftime(DATE)
 def create_project(self,name,goal):
  cur=self.db.execute("INSERT INTO projects(name,goal,created_at,status) VALUES(?,?,?,?)",(name,goal,self.fmt(self.now()),"ACTIVE"))
  self.db.commit()
  return cur.lastrowid
 def add_task(self,project_id,title,description,priority,deadline,hours,status="PENDING",progress=0,deps=None):
  deps=deps or []
  cur=self.db.execute("INSERT INTO tasks(project_id,title,description,priority,deadline,estimate_hours,status,progress,dependencies,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(project_id,title,description,priority,deadline,float(hours),status,progress,json.dumps(deps),self.fmt(self.now())))
  self.db.commit()
  return cur.lastrowid
 def project(self,pid):
  return self.db.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
 def tasks(self,pid):
  return self.db.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY id",(pid,)).fetchall()
 def tokenize(self,text):
  words=re.findall(r"[A-Za-z0-9]+",text.lower())
  stop={"the","and","for","with","from","into","that","this","then","have","will","make","build","create","project","system","using","a","an","to","of","in","on","is","are"}
  return [w for w in words if w not in stop and len(w)>2]
 def infer_tasks(self,goal):
  tokens=self.tokenize(goal)
  base=[]
  if any(x in tokens for x in ["website","web","app","application","platform","software"]):
   base=["Requirements & Scope","System Architecture","Database Design","Core Implementation","User Interface","Validation & Testing","Deployment","Documentation"]
  elif any(x in tokens for x in ["ai","agent","automation","assistant","model"]):
   base=["Requirements & Scope","Architecture & Workflow","Data & Knowledge Layer","Core AI Implementation","Tool & Automation Integration","Evaluation & Testing","Deployment","Documentation"]
  elif any(x in tokens for x in ["research","report","analysis","study"]):
   base=["Define Research Scope","Collect Information","Organize Evidence","Analyze Findings","Validate Results","Prepare Report","Review & Finalize"]
  elif any(x in tokens for x in ["marketing","campaign","business","launch"]):
   base=["Define Objectives","Research Audience","Strategy & Planning","Content & Asset Creation","Execution","Measure Results","Optimization","Final Report"]
  else:
   base=["Define Requirements","Break Down Work","Design Solution","Implement Core Work","Integrate Components","Test & Validate","Deploy or Deliver","Document & Review"]
  if tokens:
   topic=" ".join(tokens[:4])
   if len(base)>0:
    base[0]=f"{base[0]}: {topic.title()}"
  return base
 def priority_for(self,index,total):
  if index in (0,1): return 5
  if index==total-1: return 4
  if index==total-2: return 4
  return 3
 def generate_plan(self,pid,goal,days=14):
  names=self.infer_tasks(goal)
  total=len(names)
  start=self.now()
  ids=[]
  for i,title in enumerate(names):
   deadline=self.fmt(start+timedelta(days=max(1,round(days*(i+1)/total))))
   deps=[] if i==0 else [ids[-1]]
   hours=2.0 if i in (0,total-1) else 3.0
   ids.append(self.add_task(pid,title,f"Complete the {title.lower()} stage for the project goal.",self.priority_for(i,total),deadline,hours,"PENDING",0,deps))
  return ids
 def update_task(self,tid,progress=None,status=None):
  row=self.db.execute("SELECT * FROM tasks WHERE id=?",(tid,)).fetchone()
  if not row: return False
  p=row["progress"] if progress is None else max(0,min(100,int(progress)))
  s=row["status"] if status is None else status.upper()
  if p>=100:s="COMPLETED"
  elif p>0 and s=="PENDING":s="IN_PROGRESS"
  self.db.execute("UPDATE tasks SET progress=?,status=? WHERE id=?",(p,s,tid))
  self.db.commit()
  return True
 def dependency_map(self,pid):
  graph=defaultdict(list)
  indegree={}
  for t in self.tasks(pid):
   indegree[t["id"]]=0
  for t in self.tasks(pid):
   deps=json.loads(t["dependencies"])
   for dep in deps:
    if dep in indegree:
     graph[dep].append(t["id"])
     indegree[t["id"]]+=1
  return graph,indegree
 def ready_tasks(self,pid):
  tasks={t["id"]:t for t in self.tasks(pid)}
  ready=[]
  for t in tasks.values():
   if t["status"]=="COMPLETED": continue
   deps=json.loads(t["dependencies"])
   if all(tasks.get(d) and tasks[d]["status"]=="COMPLETED" for d in deps):
    deadline=datetime.strptime(t["deadline"],DATE)
    urgency=max(0,30-(deadline-self.now()).total_seconds()/86400)
    score=(-t["priority"],-urgency,t["id"])
    heapq.heappush(ready,(score,t))
  return [heapq.heappop(ready)[1] for _ in range(len(ready))]
 def topological_order(self,pid):
  graph,indegree=self.dependency_map(pid)
  q=deque([n for n,v in indegree.items() if v==0])
  order=[]
  while q:
   n=q.popleft()
   order.append(n)
   for nxt in graph[n]:
    indegree[nxt]-=1
    if indegree[nxt]==0:q.append(nxt)
  return order
 def progress(self,pid):
  tasks=self.tasks(pid)
  if not tasks:return 0
  return round(sum(t["progress"] for t in tasks)/len(tasks))
 def overdue(self,pid):
  now=self.now()
  return [t for t in self.tasks(pid) if t["status"]!="COMPLETED" and datetime.strptime(t["deadline"],DATE)<now]
 def report(self,pid):
  p=self.project(pid)
  tasks=self.tasks(pid)
  if not p:return None
  completed=sum(t["status"]=="COMPLETED" for t in tasks)
  active=sum(t["status"]=="IN_PROGRESS" for t in tasks)
  pending=sum(t["status"]=="PENDING" for t in tasks)
  overdue=self.overdue(pid)
  avg=sum(t["estimate_hours"] for t in tasks)/len(tasks) if tasks else 0
  return {"project":p["name"],"goal":p["goal"],"status":p["status"],"progress":self.progress(pid),"total_tasks":len(tasks),"completed":completed,"active":active,"pending":pending,"overdue":len(overdue),"estimated_hours":round(sum(t["estimate_hours"] for t in tasks),2),"average_task_hours":round(avg,2)}
 def auto_status(self,pid):
  tasks=self.tasks(pid)
  if tasks and all(t["status"]=="COMPLETED" for t in tasks):
   self.db.execute("UPDATE projects SET status='COMPLETED' WHERE id=?",(pid,))
  else:
   self.db.execute("UPDATE projects SET status='ACTIVE' WHERE id=?",(pid,))
  self.db.commit()
 def list_projects(self):
  return self.db.execute("SELECT * FROM projects ORDER BY id DESC").fetchall()
 def delete_project(self,pid):
  self.db.execute("DELETE FROM tasks WHERE project_id=?",(pid,))
  self.db.execute("DELETE FROM projects WHERE id=?",(pid,))
  self.db.commit()
 def close(self):
  self.db.close()
def print_header():
 print("\n"+"="*78)
 print("AUTONOMOUS PROJECT MANAGER".center(78))
 print("="*78)
def project_menu(pm,pid):
 while True:
  p=pm.project(pid)
  if not p:
   print("Project not found.");return
  pm.auto_status(pid)
  print_header()
  print(f"Project: {p['name']}")
  print(f"Goal: {p['goal']}")
  print(f"Progress: {pm.progress(pid)}%")
  print("\n1. View Tasks\n2. View Next Actions\n3. Update Task\n4. Progress Report\n5. Create More Tasks\n6. Return")
  choice=input("\nSelect: ").strip()
  if choice=="1":
   tasks=pm.tasks(pid)
   if not tasks:
    print("No tasks.")
   for t in tasks:
    deps=json.loads(t["dependencies"])
    print(f"\n#{t['id']} {t['title']}")
    print(f"Status: {t['status']} | Progress: {t['progress']}% | Priority: {t['priority']}/5")
    print(f"Deadline: {t['deadline']} | Estimate: {t['estimate_hours']}h")
    print(f"Dependencies: {deps if deps else 'None'}")
  elif choice=="2":
   ready=pm.ready_tasks(pid)
   if not ready:print("No executable tasks. Complete dependencies first.")
   for i,t in enumerate(ready[:10],1):
    print(f"{i}. #{t['id']} {t['title']} | Priority {t['priority']}/5 | Due {t['deadline']}")
  elif choice=="3":
   try:
    tid=int(input("Task ID: "))
    progress=int(input("Progress 0-100: "))
    status=input("Status [PENDING/IN_PROGRESS/COMPLETED]: ").strip().upper() or None
    if pm.update_task(tid,progress,status): print("Task updated.")
    else: print("Task not found.")
   except ValueError:print("Invalid input.")
  elif choice=="4":
   r=pm.report(pid)
   print(json.dumps(r,indent=2))
   overdue=pm.overdue(pid)
   if overdue:
    print("\nOVERDUE TASKS")
    for t in overdue:print(f"#{t['id']} {t['title']} -> {t['deadline']}")
  elif choice=="5":
   try:
    days=int(input("Plan duration in days: ") or 14)
    count=len(pm.generate_plan(pid,p["goal"],days))
    print(f"Added {count} tasks.")
   except ValueError:print("Invalid duration.")
  elif choice=="6":
   return
def create_flow(pm):
 print_header()
 name=input("Project name: ").strip()
 goal=input("Project goal: ").strip()
 if not name or not goal:
  print("Name and goal are required.");return
 try:days=int(input("Deadline horizon in days [14]: ") or 14)
 except ValueError:days=14
 pid=pm.create_project(name,goal)
 ids=pm.generate_plan(pid,goal,max(1,days))
 print(f"\nProject created with {len(ids)} intelligently planned tasks.")
 project_menu(pm,pid)
def main():
 pm=ProjectManager()
 while True:
  try:
   print_header()
   print("1. Create Autonomous Project")
   print("2. Open Project")
   print("3. Delete Project")
   print("4. Exit")
   choice=input("\nSelect: ").strip()
   if choice=="1":
    create_flow(pm)
   elif choice=="2":
    projects=pm.list_projects()
    if not projects:
     print("No projects found.");continue
    for p in projects:print(f"#{p['id']} {p['name']} | {p['status']} | {pm.progress(p['id'])}%")
    try:pid=int(input("\nProject ID: "));project_menu(pm,pid)
    except ValueError:print("Invalid project ID.")
   elif choice=="3":
    try:
     pid=int(input("Project ID: "))
     if input("Type DELETE to confirm: ").strip()=="DELETE":
      pm.delete_project(pid);print("Project deleted.")
    except ValueError:print("Invalid project ID.")
   elif choice=="4":
    break
   else:
    print("Invalid selection.")
   time.sleep(.5)
  except KeyboardInterrupt:
   break
  except Exception as e:
   print(f"Application error: {e}")
 pm.close()
 print("\nProject Manager closed.")
if __name__=="__main__":
 main()