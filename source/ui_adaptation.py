"""Use logical screen pixels (including Windows DPI) and scroll constrained forms."""
from PySide6.QtCore import QObject,QEvent,QTimer,QRect,Qt,QSize
from PySide6.QtWidgets import QApplication,QDialog,QMainWindow,QWidget,QVBoxLayout,QScrollArea,QLayout,QFormLayout

def available(widget):
 screen=widget.screen() or QApplication.primaryScreen()
 return screen.availableGeometry()

def fit(widget):
 area=available(widget);margin=16;frame=widget.frameGeometry();width=max(200,area.width()-max(0,frame.width()-widget.width())-margin);height=max(180,area.height()-max(0,frame.height()-widget.height())-margin)
 minimum=(760,480) if isinstance(widget,QMainWindow) else (320,240)
 widget.setMinimumSize(min(minimum[0],width),min(minimum[1],height))
 size=widget.size();widget.resize(min(size.width(),width),min(size.height(),height))
 frame=widget.frameGeometry();x=max(area.left()+8,min(frame.left(),area.right()-frame.width()-8));y=max(area.top()+8,min(frame.top(),area.bottom()-frame.height()-8));widget.move(x,y)

def scroll_dialog(widget):
 if widget.property('adaptiveForm') or not widget.layout():return
 # Native file pickers and platform message boxes already manage their own layout.
 if widget.metaObject().className() in ['QFileDialog','QMessageBox','QInputDialog']:return
 content=QWidget();content.setLayout(widget.layout());content.layout().setSizeConstraint(QLayout.SetMinimumSize)
 for layout in content.findChildren(QFormLayout):layout.setRowWrapPolicy(QFormLayout.WrapLongRows)
 scroll=QScrollArea(widget);scroll.setWidgetResizable(True);scroll.setWidget(content);scroll.setMinimumSize(0,0)
 outer=QVBoxLayout(widget);outer.setContentsMargins(0,0,0,0);outer.addWidget(scroll);widget.setProperty('adaptiveForm',True)

class Adapter(QObject):
 def eventFilter(self,widget,event):
  if event.type() in [QEvent.Show,QEvent.ScreenChangeInternal] and isinstance(widget,(QDialog,QMainWindow)) and widget.isWindow():
   if isinstance(widget,QDialog):scroll_dialog(widget)
   QTimer.singleShot(0,lambda w=widget:fit(w) if w.isVisible() else None)
  return False

def install(app):
 def changed(*args):
  for widget in app.topLevelWidgets():
   if isinstance(widget,(QDialog,QMainWindow)) and widget.isVisible():fit(widget)
 for screen in app.screens():
  screen.availableGeometryChanged.connect(changed);screen.logicalDotsPerInchChanged.connect(changed)
 adapter=Adapter(app);app.installEventFilter(adapter);app._screen_adapter=adapter

class FlowLayout(QLayout):
 def __init__(self,parent=None):super().__init__(parent);self.items=[];self.setContentsMargins(0,0,0,0);self.setSpacing(10)
 def addItem(self,item):self.items.append(item)
 def addStretch(self,*args):pass
 def count(self):return len(self.items)
 def itemAt(self,index):return self.items[index] if 0<=index<len(self.items) else None
 def takeAt(self,index):return self.items.pop(index) if 0<=index<len(self.items) else None
 def expandingDirections(self):return Qt.Orientation(0)
 def hasHeightForWidth(self):return True
 def heightForWidth(self,width):return self.arrange(QRect(0,0,width,0),True)
 def setGeometry(self,rect):super().setGeometry(rect);self.arrange(rect,False)
 def sizeHint(self):return self.minimumSize()
 def minimumSize(self):
  size=QSize()
  for item in self.items:size=size.expandedTo(item.minimumSize())
  return size
 def arrange(self,rect,test):
  x,y,height=rect.x(),rect.y(),0
  for item in self.items:
   size=item.sizeHint();width=min(size.width(),max(1,rect.width()))
   if x>rect.x() and x+width>rect.right()+1:x=rect.x();y+=height+self.spacing();height=0
   if not test:item.setGeometry(QRect(x,y,width,size.height()))
   x+=width+self.spacing();height=max(height,size.height())
  return y+height-rect.y()
