"""Generate a small static relief overlay for the Iberian map."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import math
import numpy as np
from PIL import Image
import requests

Z = 7
N = 2 ** Z
def tile(lon,lat):
    return int((lon+180)/360*N),int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*N)

def corner(x,y):
    return [math.degrees(math.atan(math.sinh(math.pi*(1-2*y/N)))), x/N*360-180]

west,north = tile(-13.8,45.3)
east,south = tile(-2,34.8)
tiles = [(x,y) for x in range(west,east+1) for y in range(north,south+1)]
def fetch(pos):
    x,y = pos
    response = requests.get(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png', timeout=45)
    response.raise_for_status()
    rgb = np.asarray(Image.open(BytesIO(response.content)).convert('RGB')).astype(float)
    return x,y,rgb[:,:,0]*256+rgb[:,:,1]+rgb[:,:,2]/256-32768
dem = np.zeros(((south-north+1)*256,(east-west+1)*256))
with ThreadPoolExecutor(max_workers=4) as executor:
    for x,y,z in executor.map(fetch,tiles):
        row,col = (y-north)*256,(x-west)*256
        dem[row:row+256,col:col+256] = z
dy,dx = np.gradient(dem.clip(0))
shade = np.clip((dx-dy)/95,-1,1)
rgba = np.zeros((*shade.shape,4),dtype=np.uint8)
rgba[:,:,:3] = np.where(shade[:,:,None]>0,[62,62,43],[255,255,248])
rgba[:,:,3] = (abs(shade)*72*(dem>0)).astype(np.uint8)
Image.fromarray(rgba).save(Path(__file__).resolve().parents[1]/'dist'/'relief.webp',quality=78,method=6)
print('Overlay bounds',corner(west,south+1),corner(east+1,north))
