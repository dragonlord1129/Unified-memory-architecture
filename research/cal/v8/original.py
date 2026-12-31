from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from odd import OUT,run,cases,PROFILES
run.sweep(cases([4],[p for p in PROFILES if p[3]=='stride']),OUT.parents[1]/'v8/original4.csv')
