from __future__ import annotations
import csv, json, math, sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QBrush
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QDoubleSpinBox, QSpinBox, QTableWidget, QTableWidgetItem,
    QGroupBox, QFormLayout, QSplitter, QFileDialog, QMessageBox, QLineEdit, QHeaderView)
from ballistics.engine import Shot, calculate_dope
from ballistics.catalogue import load_ammunition, build_ammo_search_index, normalize_ammo_query

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "data" / "ammunition.json").read_text(encoding="utf-8"))
AMMUNITION = load_ammunition(ROOT / "data" / "ammunition.json")
AMMO_SEARCH_INDEX = build_ammo_search_index(AMMUNITION)
APP_STYLE = """
QMainWindow,QWidget { background:#10151b; color:#dce5ec; font-family:'Segoe UI'; font-size:10pt; }
QLabel#muted { color:#8294a3; }
QLabel#hero { color:#e6edf2; font-size:20pt; font-weight:700; letter-spacing:2px; }
QGroupBox { border:1px solid #2c3945; border-radius:7px; margin-top:12px; padding:12px; font-weight:600; color:#91b7ce; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 5px; }
QComboBox,QDoubleSpinBox,QSpinBox,QLineEdit { background:#18222c; border:1px solid #344653; border-radius:4px; padding:6px; min-height:22px; selection-background-color:#2b627e; }
QPushButton { background:#1d526b; border:1px solid #34748f; border-radius:5px; padding:8px 13px; color:#f2f7fa; font-weight:600; }
QPushButton:hover { background:#286b89; }
QPushButton#secondary { background:#202a34; border-color:#3a4a57; }
QTableWidget { background:#131c24; alternate-background-color:#18232d; gridline-color:#2b3945; border:1px solid #2c3945; }
QHeaderView::section { background:#202c37; color:#9eb8c9; padding:7px; border:0; }
"""
def spin(value, lo, hi, decimals=0, suffix=""):
    w=QDoubleSpinBox(); w.setRange(lo,hi); w.setDecimals(decimals); w.setValue(value); w.setSuffix(suffix); w.setSingleStep(1 if decimals==0 else .1); return w

class DropPlot(QWidget):
    def __init__(self):
        super().__init__(); self.rows=[]; self.setMinimumHeight(190)
    def set_rows(self, rows): self.rows=rows; self.update()
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r=self.rect().adjusted(42,18,-18,-28); p.fillRect(self.rect(),QColor("#131c24"))
        p.setPen(QPen(QColor("#2b3945"),1))
        for i in range(5):
            y=r.top()+i*r.height()/4; p.drawLine(r.left(),int(y),r.right(),int(y))
        if not self.rows: return
        maxd=max(1,max(abs(x.drop_cm) for x in self.rows)); p.setPen(QPen(QColor("#54b4d3"),2))
        last=None
        for row in self.rows:
            x=r.left()+row.distance_m/max(1,self.rows[-1].distance_m)*r.width()
            y=r.center().y()+(row.drop_cm/maxd)*r.height()*.42
            if last: p.drawLine(last[0],last[1],int(x),int(y))
            last=(int(x),int(y))
        p.setPen(QColor("#8294a3")); p.drawText(4,15,"DROP"); p.drawText(r.left(),self.height()-7,"0 m"); p.drawText(r.right()-42,self.height()-7,f"{self.rows[-1].distance_m} m")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("TARKOV BALLISTIC TRACKER"); self.resize(1320,850); self.rows=[]
        root=QWidget(); self.setCentralWidget(root); outer=QVBoxLayout(root); outer.setContentsMargins(18,16,18,16)
        header=QHBoxLayout(); title=QVBoxLayout(); hero=QLabel("BALLISTIC TRACKER"); hero.setObjectName("hero"); title.addWidget(hero)
        sub=QLabel("ESCAPE FROM TARKOV  /  TRAJECTORY & DOPE WORKSPACE"); sub.setObjectName("muted"); title.addWidget(sub)
        header.addLayout(title); header.addStretch(); self.status=QLabel("LOCAL PROFILE  •  CALCULATOR"); self.status.setObjectName("muted"); header.addWidget(self.status); outer.addLayout(header)
        split=QSplitter(Qt.Horizontal); outer.addWidget(split,1)
        panel=QWidget(); panel.setMinimumWidth(310); panel.setMaximumWidth(390); formcol=QVBoxLayout(panel)
        gear=QGroupBox("WEAPON CONFIGURATION"); gf=QFormLayout(gear)
        self.weapon=QComboBox(); self.weapon.addItems(DATA.get("weapons",["Custom weapon"]))
        self.optic=QComboBox(); self.optic.addItems(DATA.get("optics",["Custom optic"]))
        self.ammo_search=QLineEdit(); self.ammo_search.setPlaceholderText("Search English in-game name or alias…")
        self.ammo=QComboBox(); self.ammo.addItems([a["name"] for a in AMMUNITION])
        self.ammo_search.textChanged.connect(self.search_ammo)
        self.velocity=spin(945,100,1500,0," m/s"); self.bc=spin(.34,.05,1.5,3)
        self.zero=spin(100,25,1000,0," m"); self.hob=spin(35,0,150,1," mm")
        self.maxrange=spin(600,100,2000,0," m"); self.step=spin(25,5,100,0," m")
        self.wind=spin(0,-30,30,1," m/s")
        for label,w in [("Weapon",self.weapon),("Optic",self.optic),("Find ammunition",self.ammo_search),("Ammunition",self.ammo),("Muzzle velocity",self.velocity),("Ballistic coefficient",self.bc),("Zero distance",self.zero),("Height over bore",self.hob),("Maximum range",self.maxrange),("Range interval",self.step),("Crosswind",self.wind)]: gf.addRow(label,w)
        formcol.addWidget(gear)
        buttons=QHBoxLayout(); calc=QPushButton("CALCULATE DOPE"); calc.clicked.connect(self.calculate); buttons.addWidget(calc); formcol.addLayout(buttons)
        save=QPushButton("SAVE LOADOUT"); save.setObjectName("secondary"); save.clicked.connect(self.save_loadout); formcol.addWidget(save)
        export=QPushButton("EXPORT CSV"); export.setObjectName("secondary"); export.clicked.connect(self.export_csv); formcol.addWidget(export)
        formcol.addStretch(); note=QLabel("DATA STATUS: STARTER VALUES\nBallistic model is an approximation. Confirm values and holds in-game."); note.setObjectName("muted"); note.setWordWrap(True); formcol.addWidget(note)
        split.addWidget(panel)
        work=QWidget(); wcol=QVBoxLayout(work); wcol.setContentsMargins(12,0,0,0)
        summary=QHBoxLayout()
        self.summary_labels=[]
        for name in ("MUZZLE VELOCITY","ZERO","MAX RANGE"):
            card=QGroupBox(name); v=QVBoxLayout(card); lab=QLabel("—"); lab.setStyleSheet("font-size:17pt;font-weight:700;color:#d6edf6"); v.addWidget(lab); summary.addWidget(card); self.summary_labels.append(lab)
        wcol.addLayout(summary)
        plotbox=QGroupBox("TRAJECTORY PROFILE"); pl=QVBoxLayout(plotbox); self.plot=DropPlot(); pl.addWidget(self.plot); wcol.addWidget(plotbox)
        results=QGroupBox("DOPE TABLE  /  MIL & MOA"); rl=QVBoxLayout(results)
        self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(["RANGE","DROP","MIL HOLD","MOA HOLD","VELOCITY","TIME","WIND"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.setAlternatingRowColors(True); rl.addWidget(self.table); wcol.addWidget(results,1)
        split.addWidget(work); split.setStretchFactor(1,1)
        self.ammo.currentIndexChanged.connect(self.load_ammo); self.load_ammo(0)
        self.calculate()
    def search_ammo(self, query):
        key = normalize_ammo_query(query)
        if not key:
            return
        exact = AMMO_SEARCH_INDEX.get(key)
        if exact is not None:
            self.ammo.setCurrentIndex(exact)
            return
        matches = [position for term, position in AMMO_SEARCH_INDEX.items() if key in term]
        if matches:
            self.ammo.setCurrentIndex(matches[0])
    def load_ammo(self,index):
        if index < 0 or index >= len(AMMUNITION): return
        a=AMMUNITION[index]; self.velocity.setValue(a["velocity_mps"]); self.bc.setValue(a.get("bc",.35))
    def calculate(self):
        try:
            shot=Shot(self.velocity.value(),self.bc.value(),self.zero.value(),self.hob.value(),int(self.step.value()),int(self.maxrange.value()),self.wind.value())
            self.rows=calculate_dope(shot)
            self.table.setRowCount(len(self.rows))
            for i,row in enumerate(self.rows):
                values=[f"{row.distance_m} m",f"{row.drop_cm:.1f} cm",f"{row.hold_mil:.2f}",f"{row.hold_moa:.2f}",f"{row.velocity_mps:.0f} m/s",f"{row.flight_time_s:.3f} s",f"{self.wind.value():.1f} m/s"]
                for j,value in enumerate(values):
                    item=QTableWidgetItem(value); item.setTextAlignment(Qt.AlignCenter); self.table.setItem(i,j,item)
            self.plot.set_rows(self.rows)
            self.summary_labels[0].setText(f"{self.velocity.value():.0f} m/s"); self.summary_labels[1].setText(f"{self.zero.value():.0f} m"); self.summary_labels[2].setText(f"{self.maxrange.value():.0f} m")
            self.status.setText(f"CALCULATED  •  {len(self.rows)} RANGE POINTS")
        except Exception as e: QMessageBox.warning(self,"Calculation error",str(e))
    def save_loadout(self):
        path=ROOT/"loadouts.json"
        try: data=json.loads(path.read_text()) if path.exists() else []
        except Exception: data=[]
        data.append({"weapon":self.weapon.currentText(),"optic":self.optic.currentText(),"ammo":self.ammo.currentText(),"velocity":self.velocity.value(),"bc":self.bc.value(),"zero":self.zero.value(),"hob":self.hob.value(),"max_range":self.maxrange.value()})
        path.write_text(json.dumps(data,indent=2),encoding="utf-8"); self.status.setText(f"LOADOUT SAVED  •  {len(data)} TOTAL")
    def export_csv(self):
        if not self.rows: self.calculate()
        path,_=QFileDialog.getSaveFileName(self,"Export dope chart","tarkov-dope.csv","CSV files (*.csv)")
        if not path: return
        with open(path,"w",newline="",encoding="utf-8") as f:
            writer=csv.writer(f); writer.writerow(["Range m","Drop cm","MIL hold","MOA hold","Velocity m/s","Flight time s"])
            for r in self.rows: writer.writerow([r.distance_m,r.drop_cm,r.hold_mil,r.hold_moa,r.velocity_mps,r.flight_time_s])
        self.status.setText("CSV EXPORTED")

if __name__=="__main__":
    app=QApplication(sys.argv); app.setStyleSheet(APP_STYLE); window=MainWindow(); window.show(); sys.exit(app.exec())
