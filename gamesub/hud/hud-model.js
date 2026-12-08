const models = {
    dialogue: { name:"电台 / 播客对白", size:[840,128], start:[.28,.85], reflow:true },
    npc: { name:"路人 NPC 字幕", size:[840,128], start:[.25,.755], reflow:true },
    lyrics: { name:"歌曲 / 歌词", size:[396,420], start:[.77,.23] },
    policeStatus: { name:"警情信息卡", size:[300,568], start:[.025,.415] },
    policeRadio: { name:"警频字幕", size:[500,324], start:[.38,.10] }
};
const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
function widthLimit(key,s) { return Math.min(150,5*Math.floor(192000/(models[key].size[0]*s*5))); }
const bottomLyricsSize=[840,96];
function lyricsPosition(x,y,scale) {
    if (y>=.60 && x>=.10 && x<=.65) return "bottom";
    return x+models.lyrics.size[0]*scale/3840>=.5 ? "right" : "left";
}
function footprint(key,x,y,scale) {
    return key==="lyrics" && lyricsPosition(x,y,scale)==="bottom" ? bottomLyricsSize : models[key].size;
}
function normalized(key,x,y,s,inputWidth=1) {
    const model=models[key], scale=clamp(s,.5,2), [w,h]=footprint(key,x,y,scale);
    const width=model.reflow ? clamp(5*Math.round((Number.isFinite(inputWidth)?inputWidth:1)*20),50,widthLimit(key,scale))/100 : 1;
    const result={x:clamp(x,0,Math.max(0,1-w*width*scale/1920)),y:clamp(y,0,Math.max(0,1-h*scale/1080)),scale};
    if (model.reflow) result.width=width;
    return result;
}
function initial() {
    return Object.fromEntries(Object.keys(models).map(key=>[key,normalized(key,...models[key].start,1)]));
}
