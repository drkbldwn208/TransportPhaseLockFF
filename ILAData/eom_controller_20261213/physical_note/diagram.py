"""Draw the two physical tuning contributions to the optical beat in vector form."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor

out = Path(__file__).resolve().parent / 'figures'
out.mkdir(exist_ok=True)
c = canvas.Canvas(str(out / 'paths.pdf'), pagesize=(490, 111))
c.setTitle('Coherent addition of prompt and resonant optical tuning')
ink, prompt, mode = '#1C3649', '#006F71', '#B74B14'
def label(x, y, s, size=10, col=ink, bold=False):
    c.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
    c.setFillColor(HexColor(col))
    c.drawCentredString(x,y,s)
def box(x, y, w, h, title, detail, col, light):
    c.setFillColor(HexColor(light))
    c.setStrokeColor(HexColor(col))
    c.roundRect(x, y, w, h, 5, stroke=1, fill=1)
    label(x+w/2,y+h/2+2,title,10,col,True)
    label(x+w/2,y+h/2-10,detail,9,ink)
def arrow(x1, x2, y, col):
    c.setStrokeColor(HexColor(col))
    c.setLineWidth(1.2)
    c.line(x1,y,x2-1,y)
    c.line(x2-5,y+3,x2,y)
    c.line(x2-5,y-3,x2,y)

box(2,34,94,43,'Drive voltage','Preamp input',ink,'#F0F4F6')
box(137,66,193,42,'Prompt index change','Electric field acts directly on index',prompt,'#E9F5F3')
box(137,3,193,42,'Resonant path','Strain changes index and length',mode,'#FFF2E9')
c.setStrokeColor(HexColor(ink))
c.line(96,55.5,115,55.5)
for y,col in [(87,prompt),(24,mode)]:
    c.setStrokeColor(HexColor(col))
    c.line(115,55.5,115,y)
    arrow(115,137,y,col)
    c.line(330,y,355,y)
    c.line(355,y,355,55.5)
arrow(355,368,55.5,ink)
c.circle(380,55.5,12)
label(380,50.6,'+',16,ink,True)
arrow(392,405,55.5,ink)
box(405,34,83,43,'Optical FM','Beat frequency',ink,'#F0F4F6')
c.showPage()
c.save()
