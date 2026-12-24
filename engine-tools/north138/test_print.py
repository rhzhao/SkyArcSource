import sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(Path('reports/world138/north/reader').resolve()))
import make
make.root=D/'edit'
make.getimages=lambda preset:[make.scratch/'proof.jpg']*28
make.book(make.parse())
