// Runs in the page. Only resolve known opaque surfaces, never assume white
// behind transparency. Preserve the underlying axe results for review.
module.exports = function measureContrast(selectors) {
  function luminance(rgb) {
    const [r,g,b] = rgb.match(/[\d.]+/g).map(Number)
      .map(value=>value/255).map(x=>x<=0.04045?x/12.92:((x+0.055)/1.055)**2.4);
    return r*.2126+g*.7152+b*.0722;
  }
  return selectors.map(selector=>{
    const nodes=Array.from(document.querySelectorAll(selector)).filter(el=>el.getClientRects().length);
    if(nodes.length!==1)return {selector,review:'ambiguous target'};
    const el=nodes[0];
    const style=getComputedStyle(el, el.matches('textarea')?'::placeholder':null);
    const foreground=style.color;
    const ring=el.closest('#balanceRing');
    let background;
    for(let ancestor=el;ancestor;ancestor=ancestor.parentElement){
      const layer=getComputedStyle(ancestor,ancestor===ring?'::before':null);
      if(layer.opacity!=='1')return {selector,review:'opacity'};
      if(background)continue;
      if(layer.backgroundImage!=='none')return {selector,review:'background image'};
      if(layer.backgroundColor!=='rgba(0, 0, 0, 0)')background=layer.backgroundColor;
    }
    if(style.opacity!=='1'||![foreground,background].every(color=>color?.startsWith('rgb('))){
      return {selector,review:'unknown or translucent surface'};
    }
    const a=luminance(foreground), b=luminance(background);
    return {selector,foreground,background,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
  });
};
