'use strict';

// Mapzen Terrarium PNGs encode metres as R * 256 + G + B / 256 - 32768.
// Shade the elevation surface using a north-west light in ground coordinates.
const ElevationRelief=L.GridLayer.extend({
  createTile(coords,done) {
    const canvas=document.createElement('canvas');
    const size=this.getTileSize().x;
    canvas.width=size;
    canvas.height=size;
    const image=new Image();
    image.crossOrigin='anonymous';
    image.onload=()=>{
      try {
        const ctx=canvas.getContext('2d',{willReadFrequently:true});
        ctx.drawImage(image,0,0,size,size);
        const pixels=ctx.getImageData(0,0,size,size);
        const rgb=pixels.data;
        const elevation=new Float32Array(size*size);
        for (let i=0;i<elevation.length;i++) {
          const j=i*4;
          elevation[i]=rgb[j]*256+rgb[j+1]+rgb[j+2]/256-32768;
        }
        const n=2**coords.z;
        const latitude=Math.atan(Math.sinh(Math.PI*(1-2*(coords.y+.5)/n)));
        const metresPerPixel=40075016.69*Math.cos(latitude)/(size*n);
        for (let y=0;y<size;y++) {
          const north=Math.max(0,y-1), south=Math.min(size-1,y+1);
          for (let x=0;x<size;x++) {
            const west=Math.max(0,x-1), east=Math.min(size-1,x+1);
            const i=y*size+x;
            const dx=(elevation[y*size+east]-elevation[y*size+west])/((east-west)*metresPerPixel);
            const dy=(elevation[south*size+x]-elevation[north*size+x])/((south-north)*metresPerPixel);
            const light=(.5*(dx+dy)+.7071)/Math.sqrt(1+dx*dx+dy*dy);
            const shade=(light-.7071)*96;
            const green=Math.max(0,Math.min(1,elevation[i]/850));
            const summit=Math.max(0,Math.min(1,(elevation[i]-850)/950));
            const j=i*4;
            rgb[j]=243-32*green+18*summit+shade;
            rgb[j+1]=242-17*green-3*summit+shade;
            rgb[j+2]=225-24*green-3*summit+shade;
            rgb[j+3]=255;
          }
        }
        ctx.putImageData(pixels,0,0);
        canvas.dataset.shaded='true';
        done(null,canvas);
      } catch (error) {
        canvas.width=size;
        done(error,canvas);
      }
    };
    image.onerror=()=>done(new Error('Elevation tile unavailable'),canvas);
    image.src='https://s3.amazonaws.com/elevation-tiles-prod/terrarium/'+coords.z+'/'+coords.x+'/'+coords.y+'.png';
    return canvas;
  }
});
