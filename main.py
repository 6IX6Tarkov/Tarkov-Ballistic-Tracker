from app import MainWindow, QApplication, APP_STYLE, sys

app = QApplication(sys.argv)
app.setStyleSheet(APP_STYLE)
window = MainWindow()
window.show()
sys.exit(app.exec())
