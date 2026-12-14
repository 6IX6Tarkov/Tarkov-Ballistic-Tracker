"""Single-page PySide6 desktop ballistic tracker."""
import sys, os, shutil, math, tempfile
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QTimer, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import *

from ballistics.engine import (Shot, calculate_dope, apply_velocity_modifiers, calibrate_drag_scale, calibrate_drag_scale_multi, drag_fit_diagnostics, calibrate_terminal_falloff_exponents, velocity_at_range, calibrate_drag_curve_multi)
from ballistics.compatibility import (load_parts, weapon_items, attachment_slots, slot_items, item_id, item_conflicts, filter_conflicting_items)
from ballistics.ammo import ammunition_items, compatible_ammunition, merge_ammunition
from ballistics.build_stats import calculate_build_stats
from ballistics.geometry import calculate_height_over_bore, normalize_weapon_geometry
from ballistics.layered_armor import (calculate_layered_armor_interaction, simulate_repeated_hits, simulate_repeated_hits_monte_carlo, simulate_shot_outcomes_monte_carlo)
from ballistics.body_hitboxes import KNOWN_BODY_HITBOX_THRESHOLDS, evaluate_body_hitbox
from ballistics.guaranteed_penetration import evaluate_guaranteed_armor_penetration
from ballistics.armor_data import armor_items, effective_coverage_pct
from ballistics.storage import read_json, write_json_atomic
from ballistics.calibration import (resolve_drag_calibration, resolve_terminal_falloff, DRAG_CALIBRATION_MODEL_VERSION, TERMINAL_CALIBRATION_MODEL_VERSION)
from ballistics.hit_outcomes import estimate_ammo_hit_outcomes

BUNDLE_ROOT=Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _prepare_user_data_directory():
    appdata=os.environ.get("APPDATA") or str(Path.home())
    preferred=Path(appdata)/"TarkovBallisticTracker"
    candidates=[preferred,Path.home()/"TarkovBallisticTracker",
                Path(tempfile.gettempdir())/"TarkovBallisticTracker"]
    attempted=set()
    for candidate in candidates:
        if candidate in attempted:
            continue
        attempted.add(candidate)
        try:
            candidate.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryFile(dir=candidate):
                pass
            return candidate
        except OSError:
            continue
    raise OSError("No writable location is available for Tarkov Ballistic Tracker user data.")


USER_DATA=_prepare_user_data_directory()
DB=USER_DATA/"ammunition.json"
PARTS_CACHE=USER_DATA/"weapon_parts.json"
GEOMETRY_DB=USER_DATA/"weapon_geometry.json"
CALIBRATION_DB=USER_DATA/"drag_calibration.json"
TERMINAL_CALIBRATION_DB=USER_DATA/"terminal_calibration.json"
if not DB.exists():
    try:
        shutil.copy2(BUNDLE_ROOT/"data"/"ammunition.json", DB)
    except OSError:
        # The app can still start with an empty local ammo list if the bundled
        # seed file is missing or the selected user-data folder is read-only.
        pass

class Plot(QWidget):
    def __init__(self):
        super().__init__(); self.rows=[]; self.setMinimumHeight(240)
    def paintEvent(self,e):
        p=QPainter(self); p.fillRect(self.rect(),QColor("#111923"))
        area=QRectF(55,15,self.width()-75,self.height()-45)
        p.setPen(QPen(QColor("#344454"),1))
        for i in range(5):
            y=area.top()+area.height()*i/4; p.drawLine(int(area.left()),int(y),int(area.right()),int(y))
        if len(self.rows)<2:
            p.setPen(QColor("#aab7c4")); p.drawText(area,Qt.AlignmentFlag.AlignCenter,"Calculate to display trajectory"); return
        xmax=self.rows[-1].distance_m; ys=[r.drop_cm for r in self.rows]; ymin,ymax=min(ys),max(ys); span=max(1,ymax-ymin)
        p.setPen(QPen(QColor("#e4b45f"),2))
        prev=None
        for r in self.rows:
            pt=(area.left()+area.width()*r.distance_m/xmax,area.bottom()-area.height()*(r.drop_cm-ymin)/span)
            if prev: p.drawLine(int(prev[0]),int(prev[1]),int(pt[0]),int(pt[1]))
            prev=pt

class GameDataWorker(QThread):
    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, cache_path, game_mode, refresh=False):
        super().__init__()
        self.cache_path = Path(cache_path)
        self.game_mode = str(game_mode)
        self.refresh = bool(refresh)

    def run(self):
        try:
            self.loaded.emit(load_parts(
                self.cache_path,self.game_mode,refresh=self.refresh
            ))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("Tarkov Ballistic Tracker"); self.resize(1420,940)
        self._parts_loader=None
        self._pending_parts_refresh=None
        ammo_payload=read_json(DB, {})
        self.user_ammo=ammo_payload.get("ammunition", []) if isinstance(ammo_payload, dict) else []
        if not isinstance(self.user_ammo, list):
            self.user_ammo=[]
        self.user_ammo=[item for item in self.user_ammo if isinstance(item, dict)]
        self.live_ammo=[]; self.ammo=self.user_ammo; self.filtered_ammo=self.ammo; self.rows=[]; self.parts=[]; self.attachment_selections={}
        self.drag_calibrations=read_json(CALIBRATION_DB, {})
        if not isinstance(self.drag_calibrations, dict):
            self.drag_calibrations={}
        self.terminal_calibrations=read_json(TERMINAL_CALIBRATION_DB, {})
        if not isinstance(self.terminal_calibrations, dict):
            self.terminal_calibrations={}
        self.damage_falloff_exponent=.91
        self.penetration_falloff_exponent=.75
        self.drag_scale=1.0; self.drag_velocity_exponent=2.0; self.live_armor=[]
        self.weapon_geometry=read_json(GEOMETRY_DB, {})
        if not isinstance(self.weapon_geometry, dict):
            self.weapon_geometry={}
        self.active_weapon_geometry_id=None
        self.build(); self.refresh_ammo(); self.refresh_parts(show_message=False)
        if self.round.currentData() and self.round.currentData().get("velocity_mps"):
            self.calculate()
    def closeEvent(self,event):
        worker=self._parts_loader
        if worker is not None and worker.isRunning():
            worker.wait(5000)
            if worker.isRunning():
                self.status.setText("GAME DATA REQUEST STILL RUNNING • CLOSE AGAIN SHORTLY")
                event.ignore()
                return
        event.accept()

    def build(self):
        self.setStyleSheet("""
        QWidget{background:#0c1219;color:#e6edf3;font-family:'Segoe UI';font-size:10pt}
        QGroupBox{border:1px solid #2b3948;border-radius:8px;margin-top:12px;padding:12px;font-weight:600}
        QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 5px;color:#e4b45f}
        QComboBox,QSpinBox,QDoubleSpinBox,QLineEdit{background:#151f2a;border:1px solid #354657;border-radius:5px;padding:6px}
        QSpinBox,QDoubleSpinBox{padding-right:38px;min-height:30px}
        QSpinBox::up-button,QDoubleSpinBox::up-button{
            subcontrol-origin:border;subcontrol-position:top right;width:34px;
            background:#d49a45;border-left:1px solid #f0c477;border-top-right-radius:4px;
        }
        QSpinBox::down-button,QDoubleSpinBox::down-button{
            subcontrol-origin:border;subcontrol-position:bottom right;width:34px;
            background:#344b5e;border-left:1px solid #526d82;border-bottom-right-radius:4px;
        }
        QSpinBox::up-button:hover,QDoubleSpinBox::up-button:hover{background:#f0b85d}
        QSpinBox::down-button:hover,QDoubleSpinBox::down-button:hover{background:#49677f}
        QSpinBox::up-button:pressed,QDoubleSpinBox::up-button:pressed{background:#b77b2e}
        QSpinBox::down-button:pressed,QDoubleSpinBox::down-button:pressed{background:#263b4c}
        QPushButton{background:#263746;border:1px solid #42596b;border-radius:5px;padding:8px 12px}
        QPushButton#go{background:#a87532;color:#101820;font-weight:700}
        QTableWidget{background:#111923;alternate-background-color:#17222e;gridline-color:#2b3948}
        QHeaderView::section{background:#202e3b;padding:7px;border:0}
        """)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); page=QWidget(); root=QVBoxLayout(page); root.setContentsMargins(22,18,22,22)
        head=QHBoxLayout(); titles=QVBoxLayout()
        t=QLabel("TARKOV  /  BALLISTIC TRACKER"); t.setStyleSheet("font-size:23pt;font-weight:800")
        sub=QLabel("SINGLE-PAGE FIRING SOLUTION  •  LOCAL DESKTOP WORKSPACE"); sub.setStyleSheet("color:#92a4b5")
        titles.addWidget(t); titles.addWidget(sub); head.addLayout(titles); head.addStretch()
        self.status=QLabel("READY"); self.status.setStyleSheet("color:#91c89b;font-weight:700"); head.addWidget(self.status); root.addLayout(head)
        grid=QGridLayout()
        ammo=QGroupBox("AMMUNITION DATABASE"); a=QFormLayout(ammo); self.round=QComboBox(); self.round.currentIndexChanged.connect(self.ammo_changed); self.ammo_note=QLabel(); self.ammo_note.setWordWrap(True)
        add=QPushButton("＋ Add round"); add.clicked.connect(self.add_round); a.addRow("Cartridge",self.round); a.addRow(self.ammo_note); a.addRow(add); grid.addWidget(ammo,0,0)
        weapon=QGroupBox("WEAPON & ZERO"); w=QFormLayout(weapon)
        self.vel=QDoubleSpinBox(); self.vel.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.vel.setRange(1,2000); self.vel.setSuffix(" m/s"); self.vel.setDecimals(1)
        self.bc=QDoubleSpinBox(); self.bc.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.bc.setRange(.05,2); self.bc.setDecimals(3)
        self.hob=QDoubleSpinBox(); self.hob.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.hob.setRange(0,150); self.hob.setSuffix(" mm"); self.hob.setValue(35)
        self.zero=QSpinBox(); self.zero.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.zero.setRange(25,2000); self.zero.setValue(100); self.zero.setSingleStep(25)
        self.weapon_name=QComboBox(); self.weapon_name.setMinimumWidth(230); self.weapon_name.setEditable(True); self.weapon_name.setInsertPolicy(QComboBox.InsertPolicy.NoInsert); self.weapon_name.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); self.weapon_name.completer().setFilterMode(Qt.MatchFlag.MatchContains); self.weapon_name.addItem("Refresh game data to load weapons", None)
        self.weapon_name.currentIndexChanged.connect(self.weapon_changed)
        self.barrel_length=QSpinBox(); self.barrel_length.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.barrel_length.setRange(0,1000); self.barrel_length.setSuffix(" mm")
        self.muzzle_device=QLineEdit(); self.muzzle_device.setPlaceholderText("Select a muzzle device below"); self.muzzle_device.setReadOnly(True)
        self.scope_name=QLineEdit(); self.scope_name.setPlaceholderText("Select a scope / optic below"); self.scope_name.setReadOnly(True)
        self.ring_height=QDoubleSpinBox(); self.ring_height.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.ring_height.setRange(0,100); self.ring_height.setDecimals(1); self.ring_height.setSuffix(" mm"); self.ring_height.setValue(10)
        self.scope_tube=QComboBox(); self.scope_tube.addItem("1 inch (25.4 mm)",25.4); self.scope_tube.addItem("30 mm",30.0); self.scope_tube.addItem("34 mm",34.0); self.scope_tube.addItem("35 mm",35.0); self.scope_tube.setCurrentIndex(1)
        self.rail_bore=QDoubleSpinBox(); self.rail_bore.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.rail_bore.setRange(0,150); self.rail_bore.setDecimals(1); self.rail_bore.setSuffix(" mm"); self.rail_bore.setValue(0); self.rail_bore.setToolTip("Measure from the bore centerline to the top surface of this weapon receiver rail.")
        self.hob.setReadOnly(True); self.hob.setToolTip("Calculated from weapon rail-to-bore height + ring height + half the scope tube diameter.")
        self.barrel_mod=QDoubleSpinBox(); self.barrel_mod.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.barrel_mod.setRange(-99,100); self.barrel_mod.setDecimals(2); self.barrel_mod.setSuffix(" %")
        self.muzzle_mod=QDoubleSpinBox(); self.muzzle_mod.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.muzzle_mod.setRange(-99,100); self.muzzle_mod.setDecimals(2); self.muzzle_mod.setSuffix(" %")
        self.weapon_mod=QDoubleSpinBox(); self.weapon_mod.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.weapon_mod.setRange(-99,100); self.weapon_mod.setDecimals(2); self.weapon_mod.setSuffix(" %")
        self.final_velocity=QLabel("—"); self.final_velocity.setStyleSheet("font-size:13pt;font-weight:700;color:#e4b45f")
        self.game_mode=QComboBox(); self.game_mode.addItems(["PVP","PVE"]); self.game_mode.currentTextChanged.connect(lambda _mode: self.refresh_parts(show_message=False))
        refresh_parts_button=QPushButton("↻ Refresh compatible parts")
        refresh_parts_button.clicked.connect(lambda: self.refresh_parts(refresh=True))
        w.addRow("Game mode",self.game_mode); w.addRow(refresh_parts_button)
        for label,widget in [("Gun / weapon",self.weapon_name),("Barrel length",self.barrel_length),("Muzzle device",self.muzzle_device),("Scope / optic",self.scope_name),("Ring height (rail to tube bottom)",self.ring_height),("Scope tube diameter / ring size",self.scope_tube),("Weapon rail to bore center",self.rail_bore),("Calculated height over bore",self.hob),("Additional manual barrel velocity modifier",self.barrel_mod),("Additional manual velocity modifier (beyond live attachments)",self.muzzle_mod),("Other manual weapon velocity modifier",self.weapon_mod),("Ammo base velocity",self.vel),("Ballistic coefficient",self.bc),("Zero distance",self.zero),("Calculated muzzle velocity",self.final_velocity)]: w.addRow(label,widget)
        self.attachment_box=QGroupBox("COMPATIBLE ATTACHMENTS"); self.attachment_form=QFormLayout(self.attachment_box)
        w.addRow(self.attachment_box)
        for control in (self.vel,self.barrel_mod,self.muzzle_mod,self.weapon_mod):
            control.valueChanged.connect(self.update_effective_velocity)
        self.ring_height.valueChanged.connect(self.update_height_over_bore)
        self.rail_bore.valueChanged.connect(self.update_height_over_bore)
        self.scope_tube.currentIndexChanged.connect(self.update_height_over_bore)
        self.rail_bore.valueChanged.connect(self.save_active_weapon_geometry)
        self.ring_height.valueChanged.connect(self.save_active_weapon_geometry)
        self.scope_tube.currentIndexChanged.connect(self.save_active_weapon_geometry)
        self.update_height_over_bore()
        grid.addWidget(weapon,0,1)
        env=QGroupBox("RANGE & ENVIRONMENT"); f=QFormLayout(env)
        self.maximum=QSpinBox(); self.maximum.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.maximum.setRange(100,2000); self.maximum.setValue(1000); self.maximum.setSingleStep(100)
        self.step=QComboBox(); self.step.addItems(["10","25","50","100"]); self.step.setCurrentText("25")
        self.wind=QDoubleSpinBox(); self.wind.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.wind.setRange(0,100); self.wind.setSuffix(" m/s"); self.wind.setDecimals(1)
        self.wind_angle=QDoubleSpinBox(); self.wind_angle.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.wind_angle.setRange(0,360); self.wind_angle.setSuffix("°"); self.wind_angle.setValue(90); self.wind_angle.setToolTip("Direction wind comes FROM: 0° headwind, 90° crosswind, 180° tailwind, 270° crosswind from the opposite side.")
        for label,widget in [("Maximum range",self.maximum),("Range interval",self.step),("Wind speed",self.wind),("Wind angle (from)",self.wind_angle)]: f.addRow(label,widget)
        grid.addWidget(env,0,2); root.addLayout(grid)
        calibration_box=QGroupBox("IN-GAME DRAG CALIBRATION")
        calibration_form=QFormLayout(calibration_box)
        self.calibration_distance=QSpinBox(); self.calibration_distance.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.calibration_distance.setRange(25,2000); self.calibration_distance.setSingleStep(25); self.calibration_distance.setValue(400); self.calibration_distance.setSuffix(" m")
        self.calibration_velocity=QDoubleSpinBox(); self.calibration_velocity.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.calibration_velocity.setRange(1,2000); self.calibration_velocity.setDecimals(1); self.calibration_velocity.setSuffix(" m/s")
        self.calibration_points=QPlainTextEdit(); self.calibration_points.setPlaceholderText("Optional multi-range fit: one distance, velocity pair per line\n100, 820\n300, 745\n500, 680"); self.calibration_points.setMaximumHeight(82)
        self.drag_cal_status=QLabel("Default drag curve • scale 1.000")
        calibrate_button=QPushButton("FIT DRAG TO MEASURED VELOCITY")
        calibrate_button.clicked.connect(self.calibrate_drag)
        calibration_form.addRow("Known range",self.calibration_distance)
        calibration_form.addRow("Measured in-game velocity (single-point fallback)",self.calibration_velocity)
        calibration_form.addRow("Multi-range measurements (distance m, velocity m/s)",self.calibration_points)
        calibration_form.addRow(calibrate_button)
        calibration_form.addRow("Active calibration",self.drag_cal_status)
        calibration_note=QLabel("Enter controlled in-game measurements as distance, velocity pairs. Three or more distinct ranges spanning at least 100 m and 2 m/s fit both drag scale and a speed-dependent drag-shape exponent; two ranges fit scale only; an empty box uses the single-point fallback. Fits are saved per ammunition item and invalidated if ballistic coefficient or effective muzzle velocity changes. Use verified measurements from repeatable no-wind or standardized-wind tests, not guessed values.")
        calibration_note.setWordWrap(True); calibration_note.setStyleSheet("color:#bdc8d2;background:#17222e;padding:8px")
        calibration_form.addRow(calibration_note)
        root.addWidget(calibration_box)
        terminal_box=QGroupBox("IN-GAME DAMAGE / PENETRATION FALLOFF CALIBRATION")
        terminal_form=QFormLayout(terminal_box)
        self.terminal_calibration_points=QPlainTextEdit()
        self.terminal_calibration_points.setPlaceholderText(
            "One measured range, damage, penetration triple per line\n"
            "100, 48, 26\n300, 44, 23\n500, 39, 20"
        )
        self.terminal_calibration_points.setMaximumHeight(88)
        self.terminal_cal_status=QLabel("Default falloff exponents • damage 0.91 • penetration 0.75")
        self.bc.valueChanged.connect(self.validate_active_drag_calibration)
        self.bc.valueChanged.connect(self.validate_active_terminal_calibration)
        terminal_button=QPushButton("FIT TERMINAL FALLOFF TO IN-GAME MEASUREMENTS")
        terminal_button.clicked.connect(self.calibrate_terminal_falloff)
        terminal_form.addRow("Measured range, damage, penetration",self.terminal_calibration_points)
        terminal_form.addRow(terminal_button)
        terminal_form.addRow("Active per-ammunition fit",self.terminal_cal_status)
        terminal_note=QLabel(
            "Enter damage and penetration values measured at known ranges for the selected round. "
            "The app converts each range to modeled impact velocity, then fits separate velocity-falloff "
            "exponents. Use controlled no-wind or standardized-wind tests and verified weapon/attachment velocity; this does not "
            "discover BSG's formula automatically."
        )
        terminal_note.setWordWrap(True); terminal_note.setStyleSheet("color:#bdc8d2;background:#17222e;padding:8px")
        terminal_form.addRow(terminal_note)
        root.addWidget(terminal_box)
        armor_box=QGroupBox("ARMOR INTERACTION / COMMUNITY-DATAMINED REFERENCE")
        armor_form=QFormLayout(armor_box)
        self.body_hitbox=QComboBox(); self.body_hitbox.addItems(list(KNOWN_BODY_HITBOX_THRESHOLDS))
        self.body_hitbox_result=QLabel("Select a target zone and calculate to check its published threshold.")
        self.armor_item=QComboBox()
        self.armor_item.addItem("Manual armor inputs",None)
        self.armor_item.currentIndexChanged.connect(self.armor_item_changed)
        self.armor_hit_zone=QComboBox(); self.armor_hit_zone.addItem("All protected zones",None)
        self.armor_zones_note=QLabel("Choose a live armor item to load its class, material, blunt throughput and protected zones.")
        self.armor_zones_note.setWordWrap(True)
        armor_form.addRow("Live armor item",self.armor_item)
        armor_form.addRow("Target body zone",self.armor_hit_zone)
        armor_form.addRow("Game-data coverage",self.armor_zones_note)
        self.armor_class=QComboBox()
        for level in range(1,7): self.armor_class.addItem(f"Class {level}",level)
        self.armor_class.setCurrentIndex(3)
        self.armor_durability=QDoubleSpinBox(); self.armor_durability.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_durability.setRange(0,100); self.armor_durability.setSuffix(" %"); self.armor_durability.setValue(100)
        self.armor_max_durability=QDoubleSpinBox(); self.armor_max_durability.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_max_durability.setRange(1,1000); self.armor_max_durability.setValue(100); self.armor_max_durability.setSuffix(" pts")
        self.armor_damage_pct=QDoubleSpinBox(); self.armor_damage_pct.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_damage_pct.setRange(0,200); self.armor_damage_pct.setSuffix(" %"); self.armor_damage_pct.setValue(100)
        self.armor_material=QComboBox()
        for material in ["Aramid","UHMWPE","Combined","Titan","Aluminium","Armor steel","Ceramic","Glass"]: self.armor_material.addItem(material,material)
        self.armor_layer2_enabled=QCheckBox("Add second armor layer")
        self.armor_layer3_enabled=QCheckBox("Add third armor layer")
        def make_layer_controls():
            cls=QComboBox()
            for level in range(1,7): cls.addItem(f"Class {level}",level)
            cls.setCurrentIndex(3)
            dur=QDoubleSpinBox(); dur.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); dur.setRange(0,100); dur.setSuffix(" %"); dur.setValue(100)
            mat=QComboBox()
            for material in ["Aramid","UHMWPE","Combined","Titan","Aluminium","Armor steel","Ceramic","Glass"]: mat.addItem(material,material)
            return cls,dur,mat
        self.armor_layer2_class,self.armor_layer2_durability,self.armor_layer2_material=make_layer_controls()
        self.armor_layer3_class,self.armor_layer3_durability,self.armor_layer3_material=make_layer_controls()
        def make_penetration_loss_control():
            control=QDoubleSpinBox(); control.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
            control.setRange(0,100); control.setDecimals(2); control.setSuffix(" %")
            control.setToolTip("Enter only a percentage measured from controlled in-game tests. Zero means unknown / not calibrated.")
            return control
        self.layer1_pen_loss=make_penetration_loss_control()
        self.layer2_pen_loss=make_penetration_loss_control()
        self.layer3_pen_loss=make_penetration_loss_control()
        self.armor_layer2_max_durability=QDoubleSpinBox(); self.armor_layer2_max_durability.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_layer2_max_durability.setRange(1,1000); self.armor_layer2_max_durability.setValue(100); self.armor_layer2_max_durability.setSuffix(" pts")
        self.armor_layer3_max_durability=QDoubleSpinBox(); self.armor_layer3_max_durability.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_layer3_max_durability.setRange(1,1000); self.armor_layer3_max_durability.setValue(100); self.armor_layer3_max_durability.setSuffix(" pts")
        self.armor_repeat_shots=QSpinBox(); self.armor_repeat_shots.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_repeat_shots.setRange(1,100); self.armor_repeat_shots.setValue(5); self.armor_repeat_shots.setSuffix(" hits")
        self.armor_wear_result=QLabel("Enter verified maximum durability to estimate successive hits.")
        self.armor_wear_result.setWordWrap(True)
        self.armor_coverage=QDoubleSpinBox(); self.armor_coverage.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_coverage.setRange(0,100); self.armor_coverage.setSuffix(" %"); self.armor_coverage.setValue(100)
        self.armor_blunt=QDoubleSpinBox(); self.armor_blunt.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); self.armor_blunt.setRange(0,100); self.armor_blunt.setSuffix(" %"); self.armor_blunt.setValue(0)
        self.armor_pen_result=QLabel("Calculate a shot to estimate penetration.")
        self.armor_damage_result=QLabel("—")
        self.armor_durability_result=QLabel("—")
        self.armor_blunt_result=QLabel("—")
        for label,widget in [
            ("Layer 1 class",self.armor_class),("Layer 1 durability remaining",self.armor_durability),
            ("Layer 1 maximum durability",self.armor_max_durability),
            ("Layer 1 material",self.armor_material),("Penetration loss after layer 1 (measured %)",self.layer1_pen_loss),("Ammo armor damage % (live when available)",self.armor_damage_pct),
            ("Layer 2",self.armor_layer2_enabled),("Layer 2 class",self.armor_layer2_class),
            ("Layer 2 durability remaining",self.armor_layer2_durability),("Layer 2 maximum durability",self.armor_layer2_max_durability),("Layer 2 material",self.armor_layer2_material),("Penetration loss after layer 2 (measured %)",self.layer2_pen_loss),
            ("Layer 3",self.armor_layer3_enabled),("Layer 3 class",self.armor_layer3_class),
            ("Layer 3 durability remaining",self.armor_layer3_durability),("Layer 3 maximum durability",self.armor_layer3_max_durability),("Layer 3 material",self.armor_layer3_material),("Penetration loss after layer 3 (measured %)",self.layer3_pen_loss),
            ("Armor coverage at impact zone",self.armor_coverage),("Blunt damage if blocked (manual)",self.armor_blunt),
            ("All-layer penetration chance",self.armor_pen_result),("Expected health damage",self.armor_damage_result),
            ("Expected blunt damage",self.armor_blunt_result),("Expected durability loss / hit",self.armor_durability_result),
            ("Consecutive hit estimate",self.armor_repeat_shots),("Armor wear + 10,000-shot outcomes",self.armor_wear_result)]:
            armor_form.addRow(label,widget)
        armor_note=QLabel("Layered reference estimate. Penetration-power deviation is shown as lower/upper bounds; the distribution inside the range is unknown, so no guessed probability is applied. Coverage and blunt damage are manual assumptions. 10,000 independent one-shot trials also report pass/block, damage percentiles, per-layer blocks, fragmentation and ricochet events. They do not model BSG's hidden layer loss, armor hitboxes, plate zones, armor class transitions, fragment damage or directional ricochet.")
        armor_note.setWordWrap(True); armor_note.setStyleSheet("color:#bdc8d2;background:#17222e;padding:8px")
        armor_form.addRow(armor_note)
        root.addWidget(armor_box)
        stats_box=QGroupBox("LIVE WEAPON BUILD STATS  /  SELECTED PARTS")
        stats_layout=QGridLayout(stats_box)
        self.build_stat_values={}
        for index,(key,label) in enumerate([
            ("ergonomics","ERGONOMICS"),
            ("vertical_recoil","VERTICAL RECOIL"),
            ("horizontal_recoil","HORIZONTAL RECOIL"),
            ("weight","WEIGHT"),
            ("accuracy_modifier","ACCURACY MODIFIER"),
        ]):
            tile=QFrame()
            tile.setStyleSheet("QFrame{background:#151f2a;border:1px solid #2b3948;border-radius:7px}")
            tile_layout=QVBoxLayout(tile)
            title=QLabel(label); title.setStyleSheet("color:#91a2b2;font-size:8pt")
            value=QLabel("—"); value.setStyleSheet("font-size:15pt;font-weight:700;color:#e4b45f")
            detail=QLabel("Base —"); detail.setStyleSheet("color:#91a2b2;font-size:8pt")
            tile_layout.addWidget(title); tile_layout.addWidget(value); tile_layout.addWidget(detail)
            stats_layout.addWidget(tile,0,index)
            self.build_stat_values[key]=(value,detail)
        self.build_stats_note=QLabel("Select a weapon to calculate its build stats. Values update as compatible parts are added.")
        self.build_stats_note.setWordWrap(True); self.build_stats_note.setStyleSheet("color:#91a2b2;font-size:8pt")
        stats_layout.addWidget(self.build_stats_note,1,0,1,5)
        root.addWidget(stats_box)
        actions=QHBoxLayout(); calc=QPushButton("CALCULATE DOPE"); calc.setObjectName("go"); calc.clicked.connect(self.calculate); actions.addWidget(calc); actions.addStretch()
        self.unit=QComboBox(); self.unit.addItems(["MIL","MOA"]); self.unit.currentTextChanged.connect(self.fill_table); actions.addWidget(QLabel("Hold unit")); actions.addWidget(self.unit); root.addLayout(actions)
        cards=QHBoxLayout(); self.metrics=[]
        for caption in ["ZERO","MUZZLE VELOCITY","DROP AT MAX","WIND DRIFT"]:
            box=QFrame(); box.setStyleSheet("QFrame{background:#151f2a;border:1px solid #2b3948;border-radius:8px}")
            lay=QVBoxLayout(box); lab=QLabel(caption); lab.setStyleSheet("color:#91a2b2;font-size:8pt"); val=QLabel("—"); val.setStyleSheet("font-size:17pt;font-weight:700;color:#e4b45f"); lay.addWidget(lab); lay.addWidget(val); cards.addWidget(box); self.metrics.append(val)
        root.addLayout(cards)
        chart=QGroupBox("TRAJECTORY PROFILE  /  DROP"); cl=QVBoxLayout(chart); self.plot=Plot(); cl.addWidget(self.plot); root.addWidget(chart)
        tablebox=QGroupBox("RANGE-BY-RANGE DOPE"); tl=QVBoxLayout(tablebox); self.table=QTableWidget(0,18)
        self.table.setHorizontalHeaderLabels(["Range m","Drop cm","Vertical hold","Wind drift cm","Wind hold","Velocity m/s","Retained %","Damage*","Pen*","Armor chance*","L1 guarantee*","Body pass*","Projectiles","Frag ≥1 / shot*","Expected frags*","Ricochet / projectile*","Energy J","Time s"]); self.table.setAlternatingRowColors(True); self.table.horizontalHeader().setStretchLastSection(True); tl.addWidget(self.table); root.addWidget(tablebox)
        note=QLabel("WEAPON SETUP: Record gun, barrel length, muzzle device and scope. Height over bore is calculated as weapon rail-to-bore height + ring height + half the scope tube diameter. Tarkov.dev does not publish reliable physical rail-to-bore dimensions, so enter that weapon-specific measurement; ring height is measured from the rail surface to the bottom of the scope tube. Barrel length and muzzle device do not independently determine HOB. Velocity modifiers remain separate manual inputs.\\n\\nACCURACY NOTICE: Simplified point-mass model with approximate drag. This is not an exact Escape from Tarkov simulation. Starter ammunition and manually entered modifiers are unverified; validate them against the current game build."); note.setWordWrap(True); note.setStyleSheet("color:#bdc8d2;background:#17222e;padding:10px;border-left:3px solid #a87532"); root.addWidget(note)
        scroll.setWidget(page); self.setCentralWidget(scroll)
    def refresh_ammo(self,select=None):
        previous=self.round.currentData() if self.round.count() else None
        wanted=select or ((previous.get("id") or previous.get("name")) if previous else None)
        self.round.blockSignals(True); self.round.clear()
        for x in self.filtered_ammo:
            self.round.addItem(x.get("name") or "Unnamed ammunition",x)
        if wanted:
            for i in range(self.round.count()):
                candidate=self.round.itemData(i) or {}
                if wanted in (candidate.get("id"),candidate.get("name")):
                    self.round.setCurrentIndex(i); break
        self.round.blockSignals(False); self.ammo_changed()
    def ammo_changed(self,*_):
        x=self.round.currentData()
        if not x:return
        self.drag_scale=1.0
        if x.get("velocity_mps") is not None:
            self.vel.setValue(float(x["velocity_mps"]))
        else:
            self.vel.setValue(0.0)
        if x.get("bc") is not None:
            self.bc.setValue(float(x["bc"]))
            bc_note=f'BC {float(x["bc"]):.3f}'
        else:
            self.bc.setValue(.35)
            bc_note='BC not supplied • .350 is a clearly marked placeholder; replace with a verified value'
        if x.get("armor_damage_pct") is not None:
            self.armor_damage_pct.setValue(max(0.0,min(200.0,float(x["armor_damage_pct"]))))
            self.armor_damage_pct.setToolTip("Loaded from current Tarkov.dev ammunition properties.")
        else:
            self.armor_damage_pct.setValue(100.0)
            self.armor_damage_pct.setToolTip("No live armor-damage stat for this round; 100% is a neutral placeholder. Enter a verified percentage manually.")
        extra=[]
        if x.get("fragmentation_chance") is not None: extra.append(f'Frag {float(x["fragmentation_chance"])*100:.1f}%')
        if x.get("ricochet_chance") is not None: extra.append(f'Ricochet {float(x["ricochet_chance"])*100:.1f}%')
        if x.get("penetration_deviation") is not None: extra.append(f'Pen deviation {x["penetration_deviation"]}')
        if x.get("penetration_chance") is not None: extra.append(f'Source pen chance {x["penetration_chance"]*100:.1f}%')
        if x.get("accuracy_modifier") is not None: extra.append(f'Acc {x["accuracy_modifier"]*100:+.1f}%')
        if x.get("recoil_modifier") is not None: extra.append(f'Recoil {x["recoil_modifier"]*100:+.1f}%')
        if x.get("bullet_mass_g") is not None: extra.append(f'{x["bullet_mass_g"]:.2f} g')
        if x.get("bullet_diameter_mm") is not None: extra.append(f'{x["bullet_diameter_mm"]:.2f} mm')
        self.ammo_note.setText(
            f'{x.get("caliber","")} • Damage {x.get("damage") if x.get("damage") is not None else "unknown"} '
            f'• Pen {x.get("penetration") if x.get("penetration") is not None else "unknown"} '
            f'• {bc_note} • {" / ".join(extra)} • {x.get("source","")}'
        )
        self.status.setText("READY" if x.get("velocity_mps") else "VELOCITY REQUIRED")
        self.validate_active_drag_calibration()
        self.update_effective_velocity()
    def validate_active_drag_calibration(self,*_):
        ammo=self.round.currentData() if hasattr(self,"round") else None
        if not ammo:
            return
        key=str(ammo.get("id") or ammo.get("name") or "")
        record=self.drag_calibrations.get(key)
        try:
            muzzle=apply_velocity_modifiers(
                self.vel.value(),self.barrel_mod.value(),self.muzzle_mod.value(),
                self.weapon_mod.value(),getattr(self,"attachment_velocity_mod",0.0)
            )
        except (TypeError,ValueError,OverflowError):
            muzzle=None
        self.drag_scale,self.drag_velocity_exponent,valid=resolve_drag_calibration(
            record,self.bc.value(),muzzle
        )
        if hasattr(self,"drag_cal_status"):
            if valid:
                status=f"Saved fit • scale {self.drag_scale:.4f} • shape {self.drag_velocity_exponent:.3f}"
                try:
                    rmse=float(record.get("rmse_mps"))
                    rmse_note=f"Stored RMSE: {rmse:.2f} m/s." if math.isfinite(rmse) else "Stored RMSE is invalid."
                except (TypeError,ValueError,OverflowError):
                    rmse_note="Residual statistics were not stored for this fit."
                tooltip=f"Fit is active for the current ballistic coefficient and effective muzzle velocity. {rmse_note}"
            elif record is not None:
                status="Saved drag fit is stale • recalibrate for this ammo/build"
                tooltip="This fit predates calibration metadata or was measured with a different ballistic coefficient or effective muzzle velocity. Default scale 1.000 is active."
            else:
                status="Default drag curve • scale 1.000"
                tooltip="No in-game drag calibration saved for this ammunition and current weapon velocity."
            self.drag_cal_status.setText(status)
            self.drag_cal_status.setToolTip(tooltip)

    def validate_active_terminal_calibration(self,*_):
        ammo=self.round.currentData() if hasattr(self,"round") else None
        if not ammo:
            return
        key=str(ammo.get("id") or ammo.get("name") or "")
        fit=self.terminal_calibrations.get(key,{})
        saved=key in self.terminal_calibrations
        try:
            muzzle=apply_velocity_modifiers(
                self.vel.value(),self.barrel_mod.value(),self.muzzle_mod.value(),
                self.weapon_mod.value(),getattr(self,"attachment_velocity_mod",0.0)
            )
            damage_exp,penetration_exp,valid=resolve_terminal_falloff(
                fit,ammo.get("damage"),ammo.get("penetration"),self.bc.value(),
                muzzle,self.drag_scale,self.drag_velocity_exponent
            )
        except (TypeError,ValueError,OverflowError):
            damage_exp,penetration_exp,valid=.91,.75,False
        self.damage_falloff_exponent=damage_exp
        self.penetration_falloff_exponent=penetration_exp
        if valid:
            status=(f"Saved fit • damage {damage_exp:.4f} • penetration {penetration_exp:.4f}")
            tooltip="Fit metadata matches current muzzle velocity, drag calibration, ballistic coefficient and ammunition base stats."
        elif saved:
            status="Saved fit is stale • recalibrate after build or ammo changes"
            tooltip="The saved fit was made with different muzzle velocity, drag calibration, ballistic coefficient or ammunition base stats; default exponents are active."
        else:
            status="Default falloff exponents • damage 0.91 • penetration 0.75"
            tooltip="No in-game terminal falloff calibration saved for this ammunition."
        if hasattr(self,"terminal_cal_status"):
            self.terminal_cal_status.setText(status)
            self.terminal_cal_status.setToolTip(tooltip)

    def armor_item_changed(self,*_):
        profile=self.armor_item.currentData() if hasattr(self,"armor_item") else None
        if not profile:
            if hasattr(self,"armor_zones_note"):
                self.armor_zones_note.setText("Manual armor inputs. No game-data armor profile selected.")
            if hasattr(self,"armor_hit_zone"):
                self.armor_hit_zone.blockSignals(True); self.armor_hit_zone.clear()
                self.armor_hit_zone.addItem("All protected zones",None)
                self.armor_hit_zone.blockSignals(False)
            return
        if profile.get("armor_class") is not None and 1 <= profile["armor_class"] <= 6:
            self.armor_class.setCurrentIndex(int(profile["armor_class"])-1)
        material_applied=False
        if profile.get("material"):
            key=str(profile["material"]).casefold().replace("_","").replace(" ","")
            material_map={"armorsteel":"Armor steel","armoredsteel":"Armor steel",
                "uhmwpe":"UHMWPE","combinedmaterials":"Combined","aluminum":"Aluminium"}
            target=material_map.get(key,str(profile["material"]).title())
            index=self.armor_material.findText(target,Qt.MatchFlag.MatchFixedString)
            if index>=0:
                self.armor_material.setCurrentIndex(index)
                material_applied=True
        if profile.get("durability") is not None:
            self.armor_durability.setValue(100.0)
            self.armor_max_durability.setValue(max(1.0,float(profile["durability"])))
        self.armor_blunt.setValue(
            max(0,min(100,profile["blunt_throughput_pct"]))
            if profile.get("blunt_throughput_pct") is not None else 0
        )
        zones_list=profile.get("zones") or []
        self.armor_hit_zone.blockSignals(True); self.armor_hit_zone.clear()
        self.armor_hit_zone.addItem("All protected zones",None)
        for zone in zones_list:self.armor_hit_zone.addItem(zone,zone)
        self.armor_hit_zone.blockSignals(False)
        zones=", ".join(zones_list) or "not supplied"
        slots=profile.get("armor_slots") or []
        ricochet=profile.get("ricochet") or {}
        ricochet_note=f" • Helmet ricochet params: {ricochet}" if ricochet else ""
        unknown_fields=[]
        if profile.get("armor_class") is None:
            unknown_fields.append("class unavailable; manual class remains active")
        if profile.get("durability") is None:
            unknown_fields.append("durability unavailable; manual maximum remains active")
        if not profile.get("material"):
            unknown_fields.append("material unavailable; manual material remains active")
        elif not material_applied:
            unknown_fields.append("material not mapped; manual material remains active")
        manual_note=(" • " + "; ".join(unknown_fields)) if unknown_fields else ""
        self.armor_zones_note.setText(
            f"Live Tarkov.dev profile • Class {profile.get('armor_class') or 'unknown'}"
            f" • Base durability {profile.get('durability') or 'unknown'}"
            f" • Zones: {zones} • Armor slots: {len(slots)}{ricochet_note}{manual_note}"
        )
    def effective_armor_coverage(self):
        profile=self.armor_item.currentData() if hasattr(self,"armor_item") else None
        zone=self.armor_hit_zone.currentData() if hasattr(self,"armor_hit_zone") else None
        return effective_coverage_pct(profile,zone,self.armor_coverage.value())
    def refresh_parts(self,refresh=False,show_message=True):
        if self._parts_loader is not None:
            self._pending_parts_refresh=(bool(refresh),bool(show_message))
            self.status.setText("GAME DATA REFRESH RUNNING • NEXT REFRESH QUEUED")
            return
        mode=self.game_mode.currentText()
        cache=USER_DATA/f"weapon_parts_{mode.lower()}.json"
        self.status.setStyleSheet("color:#e4b45f;font-weight:700")
        self.status.setText(f"LOADING {mode} GAME DATA IN BACKGROUND…")
        worker=GameDataWorker(cache,mode,refresh)
        self._parts_loader=worker
        worker.loaded.connect(self._apply_loaded_parts)
        worker.failed.connect(
            lambda message,notify=show_message:self._apply_game_data_failure(message,notify)
        )
        worker.finished.connect(
            lambda finished_worker=worker:self._parts_worker_finished(finished_worker)
        )
        worker.start()

    def _parts_worker_finished(self,worker):
        was_current=worker is self._parts_loader
        worker.deleteLater()
        if not was_current:
            return
        self._parts_loader=None
        pending=self._pending_parts_refresh
        self._pending_parts_refresh=None
        if pending:
            QTimer.singleShot(
                0,lambda request=pending:self.refresh_parts(
                    refresh=request[0],show_message=request[1]
                )
            )

    def _apply_loaded_parts(self,parts):
        try:
            self.parts=parts
            self.live_armor=armor_items(self.parts)
            if hasattr(self,"armor_item"):
                self.armor_item.blockSignals(True); self.armor_item.clear()
                self.armor_item.addItem("Manual armor inputs",None)
                for profile in self.live_armor:
                    self.armor_item.addItem(profile["name"],profile)
                self.armor_item.blockSignals(False)
            self.live_ammo=ammunition_items(self.parts)
            self.ammo=merge_ammunition(self.live_ammo,self.user_ammo)
            self.filtered_ammo=self.ammo
            self.refresh_ammo()
            weapons=weapon_items(self.parts)
            self.weapon_name.blockSignals(True); self.weapon_name.clear()
            self.weapon_name.addItem("Select weapon",None)
            for item in weapons:self.weapon_name.addItem(item.get("name") or "Unnamed weapon",item)
            self.weapon_name.blockSignals(False)
            self.weapon_changed()
            stale_cache=any(item.get("_cache_stale") for item in self.parts)
            fetched_at=next((item.get("_cache_fetched_at") for item in self.parts if item.get("_cache_fetched_at")),None)
            cache_warning=next((item.get("_cache_warning") for item in self.parts if item.get("_cache_warning")),None)
            if stale_cache:
                self.status.setStyleSheet("color:#e4b45f;font-weight:700")
                self.status.setText(f"STALE CACHE • {len(weapons)} WEAPONS • {len(self.live_armor)} ARMOR ITEMS")
                self.status.setToolTip(f"Tarkov.dev could not be reached. Using older cached game data from {fetched_at or 'an unknown date'}. Retry Refresh when online.")
            elif cache_warning:
                self.status.setStyleSheet("color:#e4b45f;font-weight:700")
                self.status.setText(f"GAME DATA READY • CACHE NOT SAVED • {len(weapons)} WEAPONS")
                self.status.setToolTip(f"Fresh Tarkov.dev data is active, but local cache persistence failed: {cache_warning}")
            else:
                self.status.setStyleSheet("color:#91c89b;font-weight:700")
                self.status.setText(f"GAME DATA READY • {len(weapons)} WEAPONS • {len(self.live_armor)} ARMOR ITEMS")
                self.status.setToolTip(f"Game data cache timestamp: {fetched_at or 'unknown'}")
            if self.round.currentData() and self.round.currentData().get("velocity_mps"):
                self.calculate()
        except (ValueError,RuntimeError,TypeError,OverflowError,KeyError) as exc:
            self._apply_game_data_failure(f"{type(exc).__name__}: {exc}",False)

    def _apply_game_data_failure(self,message,show_message=False):
        self.parts=[]
        self.live_ammo=[]
        self.live_armor=[]
        if hasattr(self,"armor_item"):
            self.armor_item.blockSignals(True)
            self.armor_item.clear()
            self.armor_item.addItem("Manual armor inputs",None)
            self.armor_item.blockSignals(False)
        self.active_weapon_geometry_id=None
        self.ammo=merge_ammunition([],self.user_ammo)
        self.filtered_ammo=self.ammo
        self.refresh_ammo()
        self.weapon_name.blockSignals(True); self.weapon_name.clear()
        self.weapon_name.addItem("Game data unavailable — type gun name",None)
        self.weapon_name.setEditable(True)
        self.weapon_name.setToolTip(f"Live game data could not be loaded: {message}")
        self.weapon_name.blockSignals(False)
        self.attachment_selections.clear()
        self.rebuild_attachment_slots()
        self.refresh_build_stats()
        self.status.setStyleSheet("color:#e4b45f;font-weight:700")
        self.status.setText(f"GAME DATA UNAVAILABLE • {message[:100]}")
        if self.round.currentData():
            self.calculate()
        if show_message:
            QMessageBox.warning(
                self,"Weapon database unavailable",
                f"Could not load Tarkov.dev weapon data. Check your connection and try Refresh.\\n\\n{message}"
            )

    def weapon_changed(self,*_):
        self.save_active_weapon_geometry()
        weapon = self.weapon_name.currentData()
        self.filtered_ammo = compatible_ammunition(weapon, self.ammo)
        self.refresh_ammo()
        self.active_weapon_geometry_id = item_id(weapon) if weapon else None
        saved = self.weapon_geometry.get(self.active_weapon_geometry_id, {}) if self.active_weapon_geometry_id else {}
        saved = normalize_weapon_geometry(saved)
        self.rail_bore.setValue(saved["rail_to_bore_mm"])
        self.ring_height.setValue(saved["ring_height_mm"])
        tube = saved["scope_tube_diameter_mm"]
        tube_index = self.scope_tube.findData(tube)
        self.scope_tube.setCurrentIndex(tube_index if tube_index >= 0 else 1)
        self.attachment_selections.clear()
        self._sync_named_equipment()
        self.rebuild_attachment_slots()
        self.refresh_build_stats()

    def save_active_weapon_geometry(self,*_):
        if not self.active_weapon_geometry_id:
            return
        self.weapon_geometry[self.active_weapon_geometry_id] = {
            "rail_to_bore_mm": self.rail_bore.value(),
            "ring_height_mm": self.ring_height.value(),
            "scope_tube_diameter_mm": self.scope_tube.currentData(),
        }
        try:
            write_json_atomic(GEOMETRY_DB, self.weapon_geometry)
        except OSError as exc:
            if hasattr(self,"status"):
                self.status.setText("LOCAL GEOMETRY NOT SAVED")
                self.status.setToolTip(f"Could not persist weapon geometry: {exc}")

    def refresh_build_stats(self):
        weapon=self.weapon_name.currentData()
        if not weapon:
            self.attachment_velocity_mod=0.0
            for value,detail in self.build_stat_values.values():
                value.setText("—"); detail.setText("Base —")
            self.build_stats_note.setText("Select a weapon to calculate its build stats.")
            self.update_effective_velocity()
            return
        by_id={item_id(part):part for part in self.parts if item_id(part)}
        selected=[by_id[key] for key in self.attachment_selections.values() if key in by_id]
        stats=calculate_build_stats(weapon,selected)
        self.attachment_velocity_mod=stats["muzzle_velocity_modifier_pct"]

        def show(key,formatter):
            value_label,detail_label=self.build_stat_values[key]
            stat=stats[key]
            if stat["final"] is None:
                value_label.setText("Not supplied")
                detail_label.setText("Base stat unavailable in game data")
                return
            value_label.setText(formatter(stat["final"]))
            base=stat["base"]
            delta=stat["delta"]
            if key=="accuracy_modifier":
                detail_label.setText("Modifier only; no direct MOA conversion is assumed")
            else:
                detail_label.setText(f"Base {formatter(base)}  •  Change {formatter(delta, signed=True)}")

        show("ergonomics",lambda v,signed=False:f"{v:+.1f}" if signed else f"{v:.1f}")
        show("vertical_recoil",lambda v,signed=False:f"{v:+.1f}" if signed else f"{v:.1f}")
        show("horizontal_recoil",lambda v,signed=False:f"{v:+.1f}" if signed else f"{v:.1f}")
        show("weight",lambda v,signed=False:f"{v:+.3f} kg" if signed else f"{v:.3f} kg")
        show("accuracy_modifier",lambda v,signed=False:f"{(v*100 if abs(v)<=1 else v):+.2f}%" if signed else f"{(v*100 if abs(v)<=1 else v):.2f}%")
        muzzle_lines = []
        for path, part_id in self.attachment_selections.items():
            if not any(token in path.casefold() for token in ("barrel", "muzzle", "suppressor", "brake", "compensator")):
                continue
            part = by_id.get(part_id)
            if not part:
                continue
            part_name = part.get("name") or part.get("shortName") or part.get("id")
            detail = next((entry for entry in stats["part_breakdown"] if entry["name"] == part_name), {})
            muzzle_lines.append(
                f"{part_name}: Ergo {detail.get('ergonomics', 0):+.1f} | "
                f"Recoil {detail.get('recoil', 0) * 100:+.1f}% | "
                f"Accuracy {detail.get('accuracy', 0) * 100:+.2f}% | "
                f"Muzzle velocity {detail.get('velocity_pct', 0):+.2f}%"
            )
        muzzle_note = "   •   ".join(muzzle_lines) if muzzle_lines else "No muzzle device selected."
        self.build_stats_note.setText(
            f"{stats['selected_parts']} installed part(s). Combined attachment recoil modifier: "
            f"{stats['recoil_modifier'] * 100:+.1f}%. Live weapon + attachment muzzle-velocity modifier: "
            f"{self.attachment_velocity_mod:+.2f}%. {muzzle_note} "
            "Tarkov.dev modifiers are used; player skills, armour penalties and durability are excluded."
        )
        self.update_effective_velocity()

    def rebuild_attachment_slots(self):
        while self.attachment_form.rowCount():
            self.attachment_form.removeRow(0)
        weapon=self.weapon_name.currentData()
        if not weapon:
            self.attachment_form.addRow(QLabel("Select a weapon to see its compatible attachment slots."))
            return
        self._render_attachment_slots(weapon,"",0,set())
        if self.attachment_form.rowCount()==0:
            self.attachment_form.addRow(QLabel("No attachment-slot data is available for this weapon."))

    def _render_attachment_slots(self,parent,path,depth,ancestors):
        if depth>=6:
            return
        parent_id=item_id(parent)
        if parent_id in ancestors:
            return
        next_ancestors=set(ancestors)
        if parent_id:
            next_ancestors.add(parent_id)
        for slot in attachment_slots(parent):
            slot_id=str(slot.get("id") or slot.get("nameId") or slot.get("name") or "slot")
            slot_path=f"{path}/{slot_id}" if path else slot_id
            by_id={item_id(part):part for part in self.parts if item_id(part)}
            selected_items=[
                (by_id[selected_id],selected_path.rsplit("/",1)[-1])
                for selected_path,selected_id in self.attachment_selections.items()
                if selected_path != slot_path
                and not selected_path.startswith(slot_path+"/")
                and not slot_path.startswith(selected_path+"/")
                and selected_id in by_id
            ]
            candidates=filter_conflicting_items(
                slot_items(slot,self.parts),selected_items,slot_id
            )
            combo=QComboBox(); combo.setMinimumWidth(260); combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            combo.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
            combo.addItem("— Empty —",None)
            for candidate in candidates:
                combo.addItem(candidate.get("name") or candidate.get("shortName") or "Unnamed item",candidate)
            wanted=self.attachment_selections.get(slot_path)
            if wanted:
                for index in range(1,combo.count()):
                    candidate=combo.itemData(index)
                    if item_id(candidate)==wanted:
                        combo.setCurrentIndex(index)
                        break
            slot_label=("  " * depth)+(slot.get("name") or slot.get("nameId") or "Attachment")
            self.attachment_form.addRow(slot_label,combo)
            combo.currentIndexChanged.connect(
                lambda _index,key=slot_path,control=combo:self._attachment_changed(key,control.currentData())
            )
            selected=combo.currentData()
            if selected:
                self._render_attachment_slots(selected,slot_path,depth+1,next_ancestors)

    def _attachment_changed(self,path,selected):
        prefix=path+"/"
        for key in list(self.attachment_selections):
            if key==path or key.startswith(prefix):
                self.attachment_selections.pop(key,None)
        if selected:
            self.attachment_selections[path]=item_id(selected)

        # Keep the newly chosen part and remove older conflicting sibling/
        # branch selections, including their dependent nested attachments.
        by_id={item_id(part):part for part in self.parts if item_id(part)}
        accepted=[]
        remove=set()
        for key,selected_id in list(self.attachment_selections.items()):
            candidate=by_id.get(selected_id)
            if not candidate:
                remove.add(key)
                continue
            conflicts=[]
            for accepted_path,accepted_item in accepted:
                if (key.startswith(accepted_path+"/")
                        or accepted_path.startswith(key+"/")):
                    continue
                if item_conflicts(
                    candidate,accepted_item,key.rsplit("/",1)[-1],
                    accepted_path.rsplit("/",1)[-1]
                ):
                    conflicts.append(accepted_path)
            if conflicts:
                if key==path:
                    for old_path in conflicts:
                        remove.update(k for k in self.attachment_selections
                                      if k==old_path or k.startswith(old_path+"/"))
                    accepted=[entry for entry in accepted
                              if not any(entry[0]==old_path or entry[0].startswith(old_path+"/")
                                         for old_path in conflicts)]
                    accepted.append((key,candidate))
                else:
                    remove.update(k for k in self.attachment_selections
                                  if k==key or k.startswith(key+"/"))
            else:
                accepted.append((key,candidate))
        for key in remove:
            self.attachment_selections.pop(key,None)

        self._sync_named_equipment()
        QTimer.singleShot(0,self.rebuild_attachment_slots)
        QTimer.singleShot(0,self.refresh_build_stats)

    def _sync_named_equipment(self):
        by_id = {item_id(part): part for part in self.parts if item_id(part)}
        muzzle, optics = [], []
        for path, selected_id in self.attachment_selections.items():
            part = by_id.get(selected_id)
            if not part:
                continue
            slot_name = path.casefold()
            props = part.get("properties") or {}
            if any(token in slot_name for token in ("muzzle", "suppressor", "brake", "compensator")):
                muzzle.append(part.get("name") or part.get("shortName") or "")
            if (any(token in slot_name for token in ("scope", "optic", "sight")) or
                    props.get("sightModes") is not None or props.get("zoomLevels") is not None):
                optics.append(part.get("name") or part.get("shortName") or "")
        self.muzzle_device.setText(" / ".join(filter(None, muzzle)))
        self.scope_name.setText(" / ".join(filter(None, optics)))

    def update_height_over_bore(self,*_):
        # Rail-to-bore + ring height + half the scope tube diameter.
        # Tarkov.dev does not publish physical rail-to-bore dimensions.
        try:
            calculated = calculate_height_over_bore(
                self.rail_bore.value(), self.ring_height.value(), self.scope_tube.currentData()
            )
            self.hob.setValue(calculated)
        except (TypeError, ValueError):
            self.hob.setValue(0)

    def update_effective_velocity(self,*_):
        if self.vel.value() <= 0:
            self.final_velocity.setText("VELOCITY REQUIRED")
            if hasattr(self,"status") and self.round.currentData():
                self.status.setText("VELOCITY REQUIRED")
            if hasattr(self,"drag_cal_status"):
                self.validate_active_drag_calibration()
            if hasattr(self,"terminal_cal_status"):
                self.validate_active_terminal_calibration()
            return
        try:
            final=apply_velocity_modifiers(
                self.vel.value(), self.barrel_mod.value(), self.muzzle_mod.value(),
                self.weapon_mod.value(), getattr(self,"attachment_velocity_mod",0.0)
            )
            self.final_velocity.setText(f"{final:.1f} m/s")
            ammo=self.round.currentData() if hasattr(self,"round") else None
            if ammo and not ammo.get("velocity_mps") and hasattr(self,"status"):
                self.status.setText("MANUAL BASE VELOCITY • VERIFY INPUT")
            if hasattr(self,"drag_cal_status"):
                self.validate_active_drag_calibration()
            if hasattr(self,"terminal_cal_status"):
                self.validate_active_terminal_calibration()
        except ValueError:
            self.final_velocity.setText("INVALID MODIFIERS")
            if hasattr(self,"drag_cal_status"):
                self.validate_active_drag_calibration()
            if hasattr(self,"terminal_cal_status"):
                self.validate_active_terminal_calibration()
    def add_round(self):
        d=QDialog(self); d.setWindowTitle("Add ammunition"); form=QFormLayout(d)
        name=QLineEdit(); caliber=QLineEdit(); vel=QDoubleSpinBox(); vel.setRange(0,2000); vel.setSuffix(" m/s")
        bc=QDoubleSpinBox(); bc.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); bc.setRange(.05,2); bc.setValue(.35); bc.setDecimals(3)
        damage=QSpinBox(); damage.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); damage.setRange(0,200); pen=QSpinBox(); pen.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus); pen.setRange(0,100)
        for label,widget in [("Name",name),("Caliber",caliber),("Velocity (0 = unknown)",vel),("BC",bc),("Damage",damage),("Penetration",pen)]:form.addRow(label,widget)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); form.addRow(buttons)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        if not name.text().strip() or not caliber.text().strip():QMessageBox.warning(self,"Missing data","Name and caliber are required.");return
        if any(x["name"].casefold()==name.text().strip().casefold() for x in self.ammo):QMessageBox.warning(self,"Duplicate","That round already exists.");return
        self.user_ammo.append({"name":name.text().strip(),"caliber":caliber.text().strip(),"velocity_mps":vel.value() or None,"bc":bc.value(),"damage":damage.value() or None,"penetration":pen.value() or None,"source":"user entered; verify","data_status":"user"})
        try:
            write_json_atomic(DB, {"note":"User-maintained fallback ammunition; live Tarkov.dev data takes precedence.","ammunition":self.user_ammo})
        except OSError as exc:
            self.user_ammo.pop()
            QMessageBox.warning(self,"Ammunition not saved",f"Could not write local ammunition data. Your new round was not added.\\n\\n{exc}")
            return
        self.ammo=merge_ammunition(self.live_ammo,self.user_ammo)
        self.filtered_ammo=compatible_ammunition(self.weapon_name.currentData(),self.ammo)
        self.refresh_ammo(name.text().strip())
    def calibrate_drag(self):
        try:
            x=self.round.currentData()
            if not x or self.vel.value() <= 0:
                raise ValueError("Enter a verified base muzzle velocity for the selected ammunition first.")
            muzzle=apply_velocity_modifiers(
                self.vel.value(), self.barrel_mod.value(), self.muzzle_mod.value(),
                self.weapon_mod.value(), getattr(self,"attachment_velocity_mod",0.0)
            )
            raw_points=self.calibration_points.toPlainText().strip()
            if raw_points:
                measurements=[]
                for line_number,line in enumerate(raw_points.splitlines(),1):
                    parts=line.replace(",", " ").split()
                    if len(parts)!=2:
                        raise ValueError(f"Measurement line {line_number} must contain: distance, velocity")
                    try:
                        measurements.append((float(parts[0]),float(parts[1])))
                    except ValueError:
                        raise ValueError(f"Measurement line {line_number} contains a non-numeric value.")
                if len(measurements)>=3:
                    fit=calibrate_drag_curve_multi(muzzle,self.bc.value(),measurements)
                    scale=fit["drag_scale"]
                    drag_exponent=fit["drag_velocity_exponent"]
                    fit_label=f"{len(measurements)}-range curve fit"
                else:
                    scale=calibrate_drag_scale_multi(
                        muzzle,self.bc.value(),measurements,self.drag_velocity_exponent
                    )
                    drag_exponent=self.drag_velocity_exponent
                    fit_label=f"{len(measurements)}-range scale fit"
            else:
                measurements=[(self.calibration_distance.value(),self.calibration_velocity.value())]
                scale=calibrate_drag_scale(
                    muzzle,self.bc.value(),self.calibration_distance.value(),
                    self.calibration_velocity.value()
                )
                drag_exponent=2.0
                fit_label="single-range scale fit"
            diagnostics=drag_fit_diagnostics(
                muzzle,self.bc.value(),measurements,scale,drag_exponent
            )
            key=str(x.get("id") or x.get("name") or "")
            if not key: raise ValueError("Selected ammunition has no stable identifier.")
            self.drag_calibrations[key]={
                "model_version":DRAG_CALIBRATION_MODEL_VERSION,
                "scale":scale,
                "ballistic_coefficient":self.bc.value(),
                "muzzle_velocity_mps":muzzle,
                "drag_velocity_exponent":drag_exponent,
                "measurement_count":len(measurements),
                "rmse_mps":diagnostics["rmse_mps"],
                "max_absolute_error_mps":diagnostics["max_absolute_error_mps"],
            }
            write_json_atomic(CALIBRATION_DB, self.drag_calibrations)
            self.drag_scale=scale
            self.drag_velocity_exponent=drag_exponent
            self.validate_active_drag_calibration()
            self.validate_active_terminal_calibration()
            self.drag_cal_status.setText(
                f"Calibrated • {fit_label} • scale {scale:.4f} • "
                f"RMSE {diagnostics['rmse_mps']:.2f} m/s • "
                f"max error {diagnostics['max_absolute_error_mps']:.2f} m/s • "
                f"shape exponent {drag_exponent:.3f}"
            )
            self.drag_cal_status.setToolTip(
                "Residual = modeled minus measured velocity. " +
                "; ".join(
                    f"{distance:g} m: {residual:+.2f} m/s"
                    for (distance, _measured), residual
                    in zip(measurements, diagnostics["residuals_mps"])
                ) +
                (" A single-point fit cannot assess drag-curve shape." if len(measurements)==1 else "")
            )
            self.status.setText("DRAG CALIBRATION SAVED")
            self.calculate()
        except (ValueError,OSError) as e:
            QMessageBox.warning(self,"Drag calibration unavailable",str(e))
    def calibrate_terminal_falloff(self):
        try:
            ammo=self.round.currentData()
            if not ammo:
                raise ValueError("Select ammunition before calibrating terminal falloff.")
            base_damage=ammo.get("damage")
            base_penetration=ammo.get("penetration")
            if base_damage is None or base_penetration is None:
                raise ValueError("The selected round needs verified base damage and penetration values.")
            key=str(ammo.get("id") or ammo.get("name") or "")
            if not key:
                raise ValueError("Selected ammunition has no stable identifier.")
            muzzle=apply_velocity_modifiers(
                self.vel.value(), self.barrel_mod.value(), self.muzzle_mod.value(),
                self.weapon_mod.value(), getattr(self,"attachment_velocity_mod",0.0)
            )
            measurements=[]
            for line_number,line in enumerate(self.terminal_calibration_points.toPlainText().strip().splitlines(),1):
                fields=line.replace(",", " ").split()
                if len(fields)!=3:
                    raise ValueError(
                        f"Measurement line {line_number} must contain: distance, damage, penetration"
                    )
                try:
                    distance,damage,penetration=(float(value) for value in fields)
                except ValueError:
                    raise ValueError(f"Measurement line {line_number} contains a non-numeric value.")
                impact=velocity_at_range(
                    muzzle,self.bc.value(),distance,self.drag_scale,
                    self.drag_velocity_exponent
                )
                measurements.append((impact,damage,penetration))
            fit=calibrate_terminal_falloff_exponents(
                float(base_damage),float(base_penetration),muzzle,measurements
            )
            self.terminal_calibrations[key]={
                "model_version":TERMINAL_CALIBRATION_MODEL_VERSION,
                "damage_exponent":fit["damage_exponent"],
                "penetration_exponent":fit["penetration_exponent"],
                "sample_count":fit["sample_count"],
                "drag_scale":self.drag_scale,
                "drag_velocity_exponent":self.drag_velocity_exponent,
                "base_damage":float(base_damage),
                "base_penetration":float(base_penetration),
                "ballistic_coefficient":self.bc.value(),
                "muzzle_velocity_mps":muzzle,
            }
            write_json_atomic(TERMINAL_CALIBRATION_DB,self.terminal_calibrations)
            self.damage_falloff_exponent=fit["damage_exponent"]
            self.penetration_falloff_exponent=fit["penetration_exponent"]
            self.validate_active_terminal_calibration()
            self.terminal_cal_status.setText(
                f"Calibrated • {fit['sample_count']} ranges • "
                f"damage exponent {fit['damage_exponent']:.4f} • "
                f"penetration exponent {fit['penetration_exponent']:.4f}"
            )
            self.terminal_cal_status.setToolTip(
                f"Log-space RMSE • damage {fit['damage_log_rmse']:.5f} • "
                f"penetration {fit['penetration_log_rmse']:.5f}"
            )
            self.calculate()
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,"Terminal calibration unavailable",str(exc))
    def calculate(self):
        try:
            x=self.round.currentData()
            if not x or self.vel.value() <= 0:raise ValueError("Enter a verified base muzzle velocity for the selected ammunition first.")
            final_velocity=apply_velocity_modifiers(
                self.vel.value(), self.barrel_mod.value(), self.muzzle_mod.value(),
                self.weapon_mod.value(), getattr(self,"attachment_velocity_mod",0.0)
            )
            shot=Shot(
                final_velocity,self.bc.value(),self.zero.value(),self.hob.value(),
                int(self.step.currentText()),self.maximum.value(),self.wind.value(),
                self.wind_angle.value(),x.get('bullet_mass_g'),x.get('damage'),
                x.get('penetration'),self.drag_scale,self.damage_falloff_exponent,
                self.penetration_falloff_exponent,self.drag_velocity_exponent
            )
            self.rows=calculate_dope(shot); self.plot.rows=self.rows; self.plot.update(); self.fill_table()
            if x.get("penetration") is not None and x.get("damage") is not None:
                terminal=self.rows[-1]
                layers=[{
                    "armor_class":self.armor_class.currentData(),
                    "durability_pct":self.armor_durability.value(),
                    "material":self.armor_material.currentData(),
                    "armor_damage_pct":self.armor_damage_pct.value(),
                    "max_durability":self.armor_max_durability.value(),
                    "penetration_loss_pct":self.layer1_pen_loss.value()
                }]
                if self.armor_layer2_enabled.isChecked():
                    layers.append({"armor_class":self.armor_layer2_class.currentData(),
                        "durability_pct":self.armor_layer2_durability.value(),
                        "material":self.armor_layer2_material.currentData(),
                        "armor_damage_pct":self.armor_damage_pct.value(),
                        "max_durability":self.armor_layer2_max_durability.value(),
                        "penetration_loss_pct":self.layer2_pen_loss.value()})
                if self.armor_layer3_enabled.isChecked():
                    layers.append({"armor_class":self.armor_layer3_class.currentData(),
                        "durability_pct":self.armor_layer3_durability.value(),
                        "material":self.armor_layer3_material.currentData(),
                        "armor_damage_pct":self.armor_damage_pct.value(),
                        "max_durability":self.armor_layer3_max_durability.value(),
                        "penetration_loss_pct":self.layer3_pen_loss.value()})
                guarantee=evaluate_guaranteed_armor_penetration(
                    terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"],
                    self.armor_class.currentData(), self.armor_durability.value(),
                    x.get("penetration_deviation") or 0
                )
                armor=calculate_layered_armor_interaction(
                    terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"],
                    terminal.damage_at_range if terminal.damage_at_range is not None else x["damage"],
                    layers,self.effective_armor_coverage(),self.armor_blunt.value(),
                    x.get("penetration_deviation") or 0
                )
                body_check=evaluate_body_hitbox(terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"], self.body_hitbox.currentText(), x.get("penetration_deviation") or 0)
                threshold_text=f"{body_check.threshold:g} pen" if body_check.threshold is not None else "not published"
                self.body_hitbox_result.setText(f"{body_check.hitbox}: {threshold_text} • {body_check.status}. Body-hitbox penetration loss after this hit is not modeled.")
                self.armor_pen_result.setText(
                    f"{armor.total_penetration_chance_pct:.1f}% nominal "
                    f"({armor.total_penetration_chance_range_pct[0]:.1f}–"
                    f"{armor.total_penetration_chance_range_pct[1]:.1f}% pen bounds) • "
                    f"L1 +15 rule: {guarantee.status} (threshold {guarantee.guaranteed_threshold:.1f}) "
                    f"at {terminal.distance_m} m • layer chances: "
                    f"{', '.join(f'{v:.1f}%' for v in armor.layer_penetration_chances_pct)}"
                )
                self.armor_damage_result.setText(f"{armor.expected_health_damage:.1f} expected damage / hit")
                self.armor_blunt_result.setText(f"{armor.expected_blunt_damage:.1f} expected blunt damage")
                self.armor_durability_result.setText(
                    " / ".join(f"L{i+1}: {v:.1f}" for i,v in enumerate(armor.expected_durability_loss))
                )
                wear=simulate_repeated_hits(
                    terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"],
                    terminal.damage_at_range if terminal.damage_at_range is not None else x["damage"],
                    layers, self.armor_repeat_shots.value(),
                    self.effective_armor_coverage(), self.armor_blunt.value(),
                    x.get("penetration_deviation") or 0
                )
                first,last=wear[0],wear[-1]
                remaining=" / ".join(
                    f"L{i+1} {pct:.1f}%" for i,pct in enumerate(last.layer_durability_pct)
                )
                monte=simulate_repeated_hits_monte_carlo(
                    terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"],
                    terminal.damage_at_range if terminal.damage_at_range is not None else x["damage"],
                    layers,self.armor_repeat_shots.value(),simulations=1000,
                    coverage_pct=self.effective_armor_coverage(),
                    blunt_damage_pct=self.armor_blunt.value(),
                    penetration_deviation=x.get("penetration_deviation") or 0,
                    seed=2026
                )
                low,median,high=monte.total_damage_percentiles
                ammo_events=estimate_ammo_hit_outcomes(x)
                fragmentation_probability=(
                    None if ammo_events.fragmentation_chance_per_projectile_pct is None
                    else ammo_events.fragmentation_chance_per_projectile_pct/100.0
                )
                ricochet_probability=(
                    None if ammo_events.ricochet_chance_per_projectile_pct is None
                    else ammo_events.ricochet_chance_per_projectile_pct/100.0
                )
                shot_mc=simulate_shot_outcomes_monte_carlo(
                    terminal.penetration_at_range if terminal.penetration_at_range is not None else x["penetration"],
                    terminal.damage_at_range if terminal.damage_at_range is not None else x["damage"],
                    layers,simulations=10000,
                    coverage_pct=self.effective_armor_coverage(),
                    blunt_damage_pct=self.armor_blunt.value(),
                    penetration_deviation=x.get("penetration_deviation") or 0,
                    projectile_count=ammo_events.projectile_count,
                    fragmentation_probability=fragmentation_probability,
                    ricochet_probability=ricochet_probability,
                    seed=2026
                )
                p5,p50,p95=shot_mc.damage_percentiles
                layer_blocks=" / ".join(
                    f"L{i+1} {count} ({rate:.1f}% of reached)"
                    for i,(count,rate) in enumerate(zip(
                        shot_mc.layer_block_counts,shot_mc.layer_block_rates_pct
                    ))
                ) or "No armor layers"
                fragment_text=(
                    "Unknown" if shot_mc.fragmented_shot_count is None
                    else f"{shot_mc.fragmented_shot_count}/10,000 rounds "
                         f"({shot_mc.fragmented_shots_rate_pct:.1f}%), "
                         f"{shot_mc.mean_fragments_per_shot:.2f} fragments/round"
                )
                ricochet_text=(
                    "Unknown" if shot_mc.ricochet_shot_count is None
                    else f"{shot_mc.ricochet_shot_count}/10,000 rounds "
                         f"({shot_mc.ricochet_shots_rate_pct:.1f}%)"
                )
                projectile_note=(
                    f"{ammo_events.projectile_count} projectile(s)/round"
                    + (" assumed because the feed has no count" if ammo_events.projectile_count_assumed else "")
                )
                durability_loss_text=" / ".join(
                    "L{} {:.3f}%".format(i+1,value)
                    for i,value in enumerate(shot_mc.mean_durability_loss_pct)
                ) or "—"
                self.armor_wear_result.setText(
                    f"Expected-value wear: after {last.shot_number} hits, "
                    f"{last.penetration_chance_pct:.1f}% all-layer pass (starts "
                    f"{first.penetration_chance_pct:.1f}%) • {remaining}.\n"
                    f"Sequential wear Monte Carlo (1,000 sequences): mean "
                    f"{monte.mean_damage_per_shot:.1f} damage/hit; total damage "
                    f"P5/P50/P95 {low:.1f}/{median:.1f}/{high:.1f}; "
                    f"all-layer pass {monte.full_penetration_rate_pct:.1f}%.\n"
                    f"10,000 independent shot trials at {terminal.distance_m} m: mean {shot_mc.mean_damage_per_shot:.1f} "
                    f"damage/shot (P5/P50/P95 {p5:.1f}/{p50:.1f}/{p95:.1f}); "
                    f"all-layer pass {shot_mc.all_layer_pass_count}/10,000 "
                    f"({shot_mc.all_layer_pass_rate_pct:.1f}%), blocked "
                    f"{shot_mc.blocked_count}/10,000 ({shot_mc.blocked_rate_pct:.1f}%), "
                    f"uncovered {shot_mc.uncovered_count}/10,000 "
                    f"({shot_mc.uncovered_rate_pct:.1f}%).\n"
                    f"Layer blocks: {layer_blocks}. Mean durability loss/shot: "
                    f"{durability_loss_text}.\n"
                    f"Independent source-event rolls (not armor-correlated): fragmentation ≥1: "
                    f"{fragment_text}; ricochet ≥1: {ricochet_text}. Event model: {projectile_note}."
                )
                self.armor_wear_result.setToolTip(
                    "10,000 independent one-shot trials use the selected starting armor durability at the final DOPE-table range; "
                    "change maximum range to move the simulated impact distance. "
                    "armor is not worn between these trials. Sequential armor wear is estimated separately "
                    "above. Penetration deviation is sampled uniformly across its +/- range. Fragmentation "
                    "and ricochet are independent per-projectile source-probability rolls, not conditioned "
                    "on armor pass/block or hit direction; fragment damage is not invented or added. "
                    "All probability curves remain community-derived "
                    "approximations, not BSG's private hit-resolution engine."
                )
            else:
                self.body_hitbox_result.setText("Unavailable — ammo penetration data missing")
                self.armor_pen_result.setText("Unavailable — ammo penetration data missing")
                self.armor_damage_result.setText("Unavailable — ammo damage data missing")
                self.armor_blunt_result.setText("Unavailable — ammo stats missing")
                self.armor_durability_result.setText("Unavailable — ammo stats missing")
                self.armor_wear_result.setText("Unavailable — ammo stats missing")
            end=self.rows[-1]
            for lab,val in zip(self.metrics,[f"{self.zero.value()} m",f"{final_velocity:.1f} m/s",f"{end.drop_cm:+.1f} cm",f"{end.wind_drift_cm:+.1f} cm"]):lab.setText(val)
            self.status.setText(f"CALCULATED • {len(self.rows)} POINTS")
        except (ValueError,RuntimeError,TypeError,OverflowError,KeyError) as e:
            self.status.setText("CHECK INPUTS")
            QMessageBox.warning(self,"Calculation unavailable",f"{type(e).__name__}: {e}")
    def fill_table(self,*_):
        self.table.setRowCount(len(self.rows)); unit=self.unit.currentText()
        for i,r in enumerate(self.rows):
            vertical=r.hold_mil if unit=="MIL" else r.hold_moa; wind=r.wind_mil if unit=="MIL" else r.wind_mil*3.43775
            armor_pass="Unknown"
            armor_guarantee="Unknown"
            body_pass="Unknown"
            ammo=self.round.currentData()
            if ammo and r.penetration_at_range is not None:
                guarantee=evaluate_guaranteed_armor_penetration(
                    r.penetration_at_range, self.armor_class.currentData(),
                    self.armor_durability.value(), ammo.get("penetration_deviation") or 0)
                armor_guarantee=guarantee.status
                body_check=evaluate_body_hitbox(r.penetration_at_range, self.body_hitbox.currentText(), ammo.get("penetration_deviation") or 0)
                body_pass=body_check.status
            if ammo and r.damage_at_range is not None and r.penetration_at_range is not None:
                layers=[{"armor_class":self.armor_class.currentData(),
                    "durability_pct":self.armor_durability.value(),
                    "material":self.armor_material.currentData(),
                    "armor_damage_pct":self.armor_damage_pct.value(),
                    "penetration_loss_pct":self.layer1_pen_loss.value()}]
                if self.armor_layer2_enabled.isChecked():
                    layers.append({"armor_class":self.armor_layer2_class.currentData(),
                        "durability_pct":self.armor_layer2_durability.value(),
                        "material":self.armor_layer2_material.currentData(),
                        "armor_damage_pct":self.armor_damage_pct.value(),
                        "penetration_loss_pct":self.layer2_pen_loss.value()})
                if self.armor_layer3_enabled.isChecked():
                    layers.append({"armor_class":self.armor_layer3_class.currentData(),
                        "durability_pct":self.armor_layer3_durability.value(),
                        "material":self.armor_layer3_material.currentData(),
                        "armor_damage_pct":self.armor_damage_pct.value(),
                        "penetration_loss_pct":self.layer3_pen_loss.value()})
                row_armor=calculate_layered_armor_interaction(
                    r.penetration_at_range,r.damage_at_range,layers,
                    self.effective_armor_coverage(),self.armor_blunt.value(),
                    ammo.get("penetration_deviation") or 0)
                armor_pass=(f"{row_armor.total_penetration_chance_pct:.1f}% "
                            f"({row_armor.total_penetration_chance_range_pct[0]:.0f}–"
                            f"{row_armor.total_penetration_chance_range_pct[1]:.0f}%)"
                            if (ammo.get("penetration_deviation") or 0) > 0
                            else f"{row_armor.total_penetration_chance_pct:.1f}%")
            outcomes=estimate_ammo_hit_outcomes(ammo)
            projectile_label=str(outcomes.projectile_count)+("*" if outcomes.projectile_count_assumed else "")
            frag_label=(
                "Unknown" if outcomes.at_least_one_fragment_pct is None
                else f"{outcomes.at_least_one_fragment_pct:.1f}%"
            )
            expected_frag_label=(
                "Unknown" if outcomes.expected_fragments_per_shot is None
                else f"{outcomes.expected_fragments_per_shot:.2f}"
            )
            ricochet_label=(
                "Unknown" if outcomes.ricochet_chance_per_projectile_pct is None
                else f"{outcomes.ricochet_chance_per_projectile_pct:.1f}%"
            )
            vals=[r.distance_m,f"{r.drop_cm:+.2f}",f"{vertical:+.2f} {unit}",f"{r.wind_drift_cm:+.2f}",f"{wind:+.2f} {unit}",f"{r.velocity_mps:.1f}",f"{r.velocity_retained_pct:.1f}%",f"{r.damage_at_range:.1f}" if r.damage_at_range is not None else "Unknown",f"{r.penetration_at_range:.1f}" if r.penetration_at_range is not None else "Unknown",armor_pass,armor_guarantee,body_pass,projectile_label,frag_label,expected_frag_label,ricochet_label,f"{r.energy_j:.0f}" if r.energy_j is not None else "Unknown",f"{r.flight_time_s:.3f}"]
            for j,v in enumerate(vals):
                item=QTableWidgetItem(str(v)); item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j in (12,13,14,15):
                    item.setToolTip(
                        "Source ammunition event probability. Fragmentation ≥1/shot uses independent "
                        "per-projectile trials; expected fragments are count × source chance. A * means "
                        "projectile count was unavailable and one projectile was assumed. These values "
                        "are not combined into damage or armor penetration because BSG's event ordering "
                        "and fragment damage rules are not fully modeled."
                    )
                self.table.setItem(i,j,item)
        self.table.resizeColumnsToContents()

if __name__=="__main__":
    app=QApplication(sys.argv); win=Window(); win.show(); sys.exit(app.exec())
