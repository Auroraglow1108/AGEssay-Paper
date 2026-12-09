"""A single scrolling report and an animated, non-percentage waiting state."""
import html,time
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QPen,QColor,QFont
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QScrollArea,QStackedWidget,QFrame

class BusyIndicator(QWidget):
 def __init__(self,parent=None):
  super().__init__(parent);self.angle=0;self.setFixedSize(46,46);self.timer=QTimer(self);self.timer.setInterval(30);self.timer.timeout.connect(self.tick)
 def tick(self):self.angle=(self.angle+5)%360;self.update()
 def showEvent(self,event):self.timer.start();super().showEvent(event)
 def hideEvent(self,event):self.timer.stop();super().hideEvent(event)
 def paintEvent(self,event):
  p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);r=QRectF(9,9,28,28);p.setPen(QPen(QColor('#818894'),2,Qt.SolidLine,Qt.RoundCap));p.drawArc(r,0,360*16);p.setPen(QPen(self.palette().windowText().color(),2.8,Qt.SolidLine,Qt.RoundCap));p.drawArc(r,int(-self.angle*16),95*16)

