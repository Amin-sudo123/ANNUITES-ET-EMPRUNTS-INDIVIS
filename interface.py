import sys
from pathlib import Path
from PySide6.QtCore import QFile, QIODevice,QDate,Qt
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow , 
    QDateEdit,
    QLabel,
    QDoubleSpinBox,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QFileDialog,
)
import json
import engine as e
import sys
from pathlib import Path
def _resource_path(relative_path: str):
    base = Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))
    return base/relative_path

class window(QMainWindow):
    def __init__(self, ui_path = "ui.ui"):
        super().__init__()
        #-------------------------------------------------------------------------------------- Opening ui.ui
        resolved_ui = _resource_path(ui_path) if Path(ui_path).is_absolute() is False and not Path(ui_path).exists() else Path(ui_path)
        ui_file = QFile(str(resolved_ui))
        #ui_file = QFile(str(Path(ui_path)))
        if not ui_file.open(QIODevice.ReadOnly):
            raise RuntimeError(f"Cannot open UI file: {ui_path} ({ui_file.errorString()})")

        loader = QUiLoader()
        self.ui = loader.load(ui_file)
        ui_file.close()

        if self.ui is None:
            raise RuntimeError(f"Failed to load UI file: {loader.errorString()}")
        if isinstance(self.ui, QMainWindow):
            self.setCentralWidget(self.ui.centralWidget())
            if self.ui.menuBar():
                self.setMenuBar(self.ui.menuBar())
            if self.ui.statusBar():
                self.setStatusBar(self.ui.statusBar())
            self.setWindowTitle(self.ui.windowTitle())
        else:
            self.setCentralWidget(self.ui)
        #------------------------------------------------------------------------------------------ Annuitie

        self.annuitie=e.annuitie()
        #Style 
        self.ui.a_table_f.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.ui.a_table_r.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.ui.a_rate.setDecimals(5)
        self.ui.a_evaluation_date.setCalendarPopup(True)
        self.ui.a_evaluation_date.setDate(QDate.currentDate())
        #self.ui.a_rate.setRange(-100.0, 1000.0)
        # lier les fonctions avec les boutons
        self.ui.a_calculate.clicked.connect(self.annuitie_calculate)
        self.ui.a_ajo.clicked.connect(self.t_add)
        self.ui.a_sup.clicked.connect(self.t_del)

        #------------------------------------------------------------------------------------------- Emprunt indivis
        self.emprunt = e.emprunt_indivis(self.ui.capital.value())
        #Style
        self.ui.em_tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.ui.taux_periode.setDecimals(5)
        self.ui.capital.setRange(0.0, 1_000_000_000.0)
        self.ui.capital.setDecimals(3)
        self.ui.genere_tab.clicked.connect(self.em_generer)

        #----------------------------------------------------------------------------------------------
        self.ui.save.clicked.connect(self.save_project)
        self.ui.load.clicked.connect(self.load_project)
    def del_row(self, table: QTableWidget) -> None:
        row = table.currentRow()
        if row < 0 and table.rowCount() > 0:
            row = table.rowCount() - 1
        if row >= 0:
            table.removeRow(row)
    def add_flux(self):
        table=self.ui.a_table_f
        row = table.rowCount()
        table.insertRow(row)

        date_edit = QDateEdit()
        date_edit.setCalendarPopup(True)
        date_edit.setDate(QDate.currentDate())

        montant = QDoubleSpinBox()
        montant.setRange(-1_000_000_000.0, 1_000_000_000.0)
        montant.setDecimals(3)
        L_taux=QLabel(f"{self.annuitie.get_rate_at(date_edit.date().toPython()):.4f}")
        table.setCellWidget(row, 0, montant)
        table.setCellWidget(row, 1, date_edit)
        table.setCellWidget(row, 2, L_taux)  
    def add_rate(self):
            table=self.ui.a_table_r
            row = table.rowCount()
            table.insertRow(row)
    
            date_edit = QDateEdit()
            date_edit.setCalendarPopup(True)
            date_edit.setDate(QDate.currentDate())
    
            r = QDoubleSpinBox()
            r.setRange(-100.0, 1000.0)
            r.setDecimals(5)
            table.setCellWidget(row, 0, r)
            table.setCellWidget(row, 1, date_edit) 
    
    
    
    
    
    
    def t_add(self):
        tab_i=self.ui.a_tab.currentIndex()
        if tab_i==0:
            self.add_flux()
        else:
            self.add_rate()

    def t_del(self):
        tab_i=self.ui.a_tab.currentIndex()
        if tab_i==0:
            self.del_row(self.ui.a_table_f)
        else:
            self.del_row(self.ui.a_table_r)
        

    def sync_a(self):
        self.annuitie.global_rate=self.ui.a_rate.value()/100
        self.annuitie.day_base=360+5*self.ui.a_base.currentIndex()
        self.annuitie.evaluation_date=self.ui.a_evaluation_date.date().toPython()
        self.annuitie.flows.clear()
        for row in range(self.ui.a_table_f.rowCount()):
            d_widget = self.ui.a_table_f.cellWidget(row, 1)
            v_widget = self.ui.a_table_f.cellWidget(row, 0)
            if isinstance(d_widget, QDateEdit) and isinstance(v_widget, QDoubleSpinBox):
                self.annuitie.add_flow(
                    e.annuitie_flow(
                        amount=v_widget.value(),
                        date=d_widget.date().toPython(),
                    )
                )

        self.annuitie.rates.clear()
        for row in range(self.ui.a_table_r.rowCount()):
            d_widget = self.ui.a_table_r.cellWidget(row, 1)
            r_widget = self.ui.a_table_r.cellWidget(row, 0)
            if isinstance(d_widget, QDateEdit) and isinstance(r_widget, QDoubleSpinBox):
                self.annuitie.add_rate(
                    e.rate_change(
                        rate=r_widget.value()/100.0,
                        date=d_widget.date().toPython(),
                    )
                )
        self.annuitie.update()
        tab = self.ui.a_table_f
        for row in range(tab.rowCount()):
            d_w = tab.cellWidget(row, 1)
            l_w = tab.cellWidget(row, 2)
            if isinstance(d_w, QDateEdit) and isinstance(l_w, QLabel):
                l_w.setText(f"{100*self.annuitie.get_rate_at(d_w.date().toPython()):.4f}")
    def annuitie_calculate(self):
        self.sync_a()
        r=self.annuitie.calculate()
        self.ui.a_result.setText(f"{r:.4f}")
        g=r-sum([ f.amount for f in self.annuitie.flows])
        self.ui.a_gain.setText(f"{g:.4f}")


    def show_warning(self, msg: str):
        QMessageBox.warning(self, "Attention", msg)
    def sync_em(self):
        p_d=self.ui.differe_periode.value()
        self.emprunt.c=self.ui.capital.value()
        self.emprunt.n_p=self.ui.nombre_periode.value()
        self.emprunt.t=self.ui.taux_periode.value()/100.0
        self.emprunt.b_a=360+5*self.ui.base_annee.currentIndex()
        self.emprunt.m=self.ui.mode.currentIndex()
        self.emprunt.diff=p_d>0
        self.emprunt.p_d=p_d
        self.emprunt.t_d=self.ui.type_differe.currentIndex()+1
        self.ui.mes.setText("")

    def em_generer(self):
        try:
            self.sync_em()
            table=self.ui.em_tab
            if self.emprunt.m==3 and self.ui.em_tab.rowCount()!=self.emprunt.n_p:
                table.setRowCount(0)
                for i in range(self.emprunt.n_p):
                    row = table.rowCount()
                    table.insertRow(row)
                    vals = [
                        str(i+1),
                        f"{self.emprunt.c:.4f}",
                        f"{self.emprunt.c*self.emprunt.t:.4f}",
                        f"",
                        f"{self.emprunt.c*self.emprunt.t:.4f}",
                        f"{self.emprunt.c:.4f}",
                    ]
                    for col, val in enumerate(vals):
                        item = QTableWidgetItem(val)
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                        if not (col == 3):
                            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                        table.setItem(row,col,item)
            if self.emprunt.m==3 :
                self.ui.mes.setText("vous peuvez modifiet L'amortissemment ")
                self.emprunt.a.clear()
                for r in range(table.rowCount()):
                    it = table.item(r, 3)
                    if it is None or it.text().strip() == "":
                        raise ValueError("Remplir tous les amortissements.")
                    self.emprunt.a.append(float(it.text().strip().replace(",", ".")))
                s=sum(self.emprunt.a)
                if abs(s - self.emprunt.c) > 1e-4:
                    raise ValueError(f"La some des amortissements doit etre egale a la capital. Le capital restant est {self.emprunt.c-s}")
            lignes = self.emprunt.calculer()
        except ValueError as err:
            self.show_warning(str(err))
            return
        tab = self.ui.em_tab
        tab.setRowCount(0)
        for row, l in enumerate(lignes):
            tab.insertRow(row)
            vals = [
                str(l.periode),
                f"{l.c_debut:.4f}",
                f"{l.interet:.4f}",
                f"{l.amortissement:.4f}",
                f"{l.annuite:.4f}",
                f"{l.c_fin:.4f}",
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                if not (self.emprunt.m == 3 and col == 3):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tab.setItem(row,col,item)



    def _rebuild_annuitie_ui(self):
        self.ui.a_rate.setValue(self.annuitie.global_rate*100.0)
        idx_base=(self.annuitie.day_base-360)//5
        if 0<=idx_base<self.ui.a_base.count():
            self.ui.a_base.setCurrentIndex(idx_base)
        ed=self.annuitie.evaluation_date
        self.ui.a_evaluation_date.setDate(QDate(ed.year, ed.month, ed.day))
        tab_r=self.ui.a_table_r
        tab_r.setRowCount(0)
        for r_item in self.annuitie.rates:
            row=tab_r.rowCount()
            tab_r.insertRow(row)
            r_spin=QDoubleSpinBox()
            r_spin.setRange(-100.0, 1000.0)
            r_spin.setDecimals(5)
            r_spin.setValue(r_item.rate * 100.0)
            d_edit=QDateEdit()
            d_edit.setCalendarPopup(True)
            d_edit.setDate(QDate(r_item.date.year,r_item.date.month,r_item.date.day))
            tab_r.setCellWidget(row,0,r_spin)
            tab_r.setCellWidget(row,1,d_edit)
        tab_f=self.ui.a_table_f
        tab_f.setRowCount(0)
        for f_item in self.annuitie.flows:
            row=tab_f.rowCount()
            tab_f.insertRow(row)
            montant = QDoubleSpinBox()
            montant.setRange(-1_000_000_000.0, 1_000_000_000.0)
            montant.setDecimals(3)
            montant.setValue(f_item.amount)
            date_edit = QDateEdit()
            date_edit.setCalendarPopup(True)
            date_edit.setDate(QDate(f_item.date.year,f_item.date.month,f_item.date.day))
            rate_pct=100.0*self.annuitie.get_rate_at(f_item.date)
            l_taux=QLabel(f"{rate_pct:.4f}")
            tab_f.setCellWidget(row,0,montant)
            tab_f.setCellWidget(row,1,date_edit)
            tab_f.setCellWidget(row,2,l_taux)
    def _rebuild_emprunt_ui(self):
        self.ui.capital.setValue(self.emprunt.c)
        self.ui.nombre_periode.setValue(self.emprunt.n_p)
        self.ui.taux_periode.setValue(self.emprunt.t*100.0)
        idx_ba=(self.emprunt.b_a-360)//5
        if 0<=idx_ba<self.ui.base_annee.count():
            self.ui.base_annee.setCurrentIndex(idx_ba)
        if 0<=self.emprunt.m<self.ui.mode.count():
            self.ui.mode.setCurrentIndex(self.emprunt.m)
        self.ui.differe_periode.setValue(self.emprunt.p_d if self.emprunt.diff else 0)
        idx_td=self.emprunt.t_d-1
        if 0<=idx_td<self.ui.type_differe.count():
            self.ui.type_differe.setCurrentIndex(idx_td)
        tab=self.ui.em_tab
        tab.setRowCount(0)
        for row, l in enumerate(self.emprunt.table):
            tab.insertRow(row)
            vals =[
                str(l.periode),
                f"{l.c_debut:.4f}",
                f"{l.interet:.4f}",
                f"{l.amortissement:.4f}",
                f"{l.annuite:.4f}",
                f"{l.c_fin:.4f}",
            ]
            for col, val in enumerate(vals):
                item=QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                if not (self.emprunt.m==3 and col==3):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tab.setItem(row,col,item)
    def save_project(self):
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer le projet", "", "JSON Files (*.json)")
        if not path:
            return
        if not path.endswith(".json"):
            path+=".json"
        try:
            self.sync_a()
            self.sync_em()
            if self.emprunt.m == 3 and self.ui.em_tab.rowCount() == self.emprunt.n_p:
                vals=[]
                for r in range(self.emprunt.n_p):
                    it=self.ui.em_tab.item(r, 3)
                    if it is not None and it.text().strip()!="":
                        vals.append(float(it.text().strip().replace(",", ".")))
                if len(vals)==self.emprunt.n_p:
                    self.emprunt.a=vals
            e.save_project_json(self.annuitie,self.emprunt,path)
        except (OSError, ValueError) as err:
            self.show_warning(str(err))
    def load_project(self):
        path,_=QFileDialog.getOpenFileName(self, "Charger le projet", "", "JSON Files (*.json)")
        if not path:
            return
        try:
            self.annuitie, self.emprunt=e.load_project_json(path)
            self._rebuild_annuitie_ui()
            self._rebuild_emprunt_ui()
            self.sync_a()
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as err:
            self.show_warning(f"Fichier projet invalide : {err}")
if __name__ == "__main__":
    app=QApplication(sys.argv)
    window=window("ui.ui")
    window.show()
    sys.exit(app.exec())