from dataclasses import dataclass , asdict
from datetime import date, datetime, timedelta
import json
@dataclass
class annuitie_flow:
    amount: float = 0.0
    date: date = date.today()

@dataclass
class rate_change:
    rate: float = 0.0
    date: date = date.today()


class annuitie :
    def __init__(self,evaluation_date=date.today(),day_base=360,global_rate=0.05):
        self.evaluation_date=evaluation_date
        self.day_base=day_base
        self.global_rate=global_rate
        self.flows=[]
        self.rates=[]

    def add_flow(self,flow):
        self.flows.append(flow)
    def add_rate(self,rate):
        self.rates.append(rate)
    def update(self):
        self.rates.sort(key=lambda r : r.date)
        self.flows.sort(key=lambda f : f.date)
    
    def get_days(self,start,end):
        return (end - start).days
    def get_rate_at(self,date):
        f=self.global_rate
        for r in self.rates:
            if date>=r.date:
                f=r.rate
            else:
                break
        return f
    def get_factor(self,start,end):
        f=1.0
        if start>end:
            return f
        
        current_date=start
        current_rate=self.get_rate_at(start)
        for r in self.rates:
            if start <= r.date <=end:
                days=(r.date-current_date).days
                f*=(1+current_rate)**(days/self.day_base)
                current_rate=r.rate
                current_date=r.date
        days=(end-current_date).days
        f*=(1+current_rate)**(days/self.day_base)

        return f
    def calculate(self):
        self.update()
        s=0
        for f in self.flows :
            if f.date<=self.evaluation_date :
                s+=f.amount*self.get_factor(f.date,self.evaluation_date)
            else:
                s+=f.amount/self.get_factor(self.evaluation_date,f.date)
        return s



@dataclass
class emprunt_ligne:
    periode: int
    c_debut: float
    interet: float
    amortissement: float
    annuite: float
    c_fin: float


class emprunt_indivis :
    def __init__(self,
                capital_debut,
                nombre_periode=5,
                taux_global=0.05,
                mode=0,
                base_annee=360,
                differe=False,
                periode_differe=0,
                type_differe=0):
        self.c=capital_debut
        self.t=taux_global
        self.b_a=base_annee
        self.m=mode
        self.diff=differe
        self.p_d=periode_differe
        self.n_p=nombre_periode
        self.t_d=type_differe
        self.table=[]
        self.a=[ 0 for i in range(self.n_p)]#les amortissements

    def calculer(self):
        self.table.clear()
        if self.n_p<1:
            raise ValueError("nombre de periode doit etre >=1")
        p_d = self.p_d if self.diff else 0
        if p_d >= self.n_p:
            raise ValueError("periode differe doit etre strictement inferieur a nombre de periode")
        s = float(self.c)
        for i in range(p_d):
            I = 0.0
            if self.t_d==1:
                I=s*self.t
                e=emprunt_ligne(i+1,s,I,0,I,s)
            elif self.t_d==2:
                I=s*self.t
                e=emprunt_ligne(i+1,s,I,0,0,s+I)
                s+=I
            else:
                e=emprunt_ligne(i+1,s,0,0,0,s)
            self.table.append(e)
        n_act=self.n_p-p_d
        if self.m==0:
            if abs(self.t)<1e-12:
                m=s/n_act
                a=s/n_act
            else:
                m=(s*self.t)/((1+self.t)**n_act-1)
                a=(s*self.t)/(1-(1+self.t)**(-n_act))
            for j in range(n_act):
                I= s*self.t
                mn=m*((1+self.t)**j)
                c_fin=s-mn
                self.table.append(emprunt_ligne(p_d+j+1,s,I,mn,a,c_fin))
                s=c_fin
        elif self.m==1:
            m=s/n_act
            for j in range(n_act):
                I=s*self.t
                c_fin=s-m
                self.table.append(emprunt_ligne(p_d+j+1,s,I,m,m+I,c_fin))
                s=c_fin
        elif self.m==2:
            for j in range(n_act-1):
                I=s*self.t
                self.table.append(emprunt_ligne(p_d+j+1,s,I,0,I,s))
            I=s*self.t
            self.table.append(emprunt_ligne(self.n_p,s,I,s,s+I,0))
            s=0
        elif self.m==3:
            for j in range(n_act):
                idx=(p_d+j)if len(self.a)==self.n_p else j
                I=s*self.t
                am=self.a[idx]
                c_fin=s-am
                self.table.append(emprunt_ligne(p_d+j+1,s,I,am,I+am,c_fin))
                s=c_fin
        return self.table

def save_project_json(ann, em, filepath: str) -> None:
    payload = {
        "annuitie": {
            "evaluation_date": ann.evaluation_date.isoformat(),
            "day_base": ann.day_base,
            "global_rate": ann.global_rate,
            "flows": [
                {"amount": f.amount, "date": f.date.isoformat()}
                for f in ann.flows
            ],
            "rates": [
                {"rate": r.rate, "date": r.date.isoformat()}
                for r in ann.rates
            ],
        },
        "emprunt": {
            "capital_debut": em.c,
            "nombre_periode": em.n_p,
            "taux_global": em.t,
            "mode": em.m,
            "base_annee": em.b_a,
            "differe": em.diff,
            "periode_differe": em.p_d,
            "type_differe": em.t_d,
            "a": list(em.a),
            "table": [asdict(row) for row in em.table],
        },
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def load_project_json(filepath: str):
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    a_data = data["annuitie"]
    ann = annuitie(
        evaluation_date=date.fromisoformat(a_data["evaluation_date"]),
        day_base=int(a_data["day_base"]),
        global_rate=float(a_data["global_rate"]),
    )
    for item in a_data.get("flows", []):
        ann.add_flow(
            annuitie_flow(
                amount=float(item["amount"]),
                date=date.fromisoformat(item["date"]),
            )
        )
    for item in a_data.get("rates", []):
        ann.add_rate(
            rate_change(
                rate=float(item["rate"]),
                date=date.fromisoformat(item["date"]),
            )
        )
    ann.update()

    e_data = data["emprunt"]
    em = emprunt_indivis(
        capital_debut=float(e_data["capital_debut"]),
        nombre_periode=int(e_data["nombre_periode"]),
        taux_global=float(e_data["taux_global"]),
        mode=int(e_data["mode"]),
        base_annee=int(e_data["base_annee"]),
        differe=bool(e_data["differe"]),
        periode_differe=int(e_data["periode_differe"]),
        type_differe=int(e_data["type_differe"]),
    )
    em.a = [float(x) for x in e_data.get("a", [])]
    em.table = [emprunt_ligne(**row) for row in e_data.get("table", [])]

    return ann, em