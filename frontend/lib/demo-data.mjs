// Public, fictional material only. The demo has no API, uploads, user data or persistence.
export const demoDocument = {
  name: "Aurora Community Garden — project brief.md",
  sections: [
    {id:"S1", title:"Overview", text:"Aurora Community Garden is a fictional project that will open on June 15. It will provide shared planting beds and a small learning space for neighborhood volunteers."},
    {id:"S2", title:"Water and maintenance", text:"The garden uses two 400-liter rainwater tanks. Volunteers check the water level every Monday and water planting beds on Tuesday and Friday."},
    {id:"S3", title:"Volunteer schedule", text:"The garden welcomes volunteers on Saturdays from 9 a.m. to noon. New volunteers receive a 20-minute orientation before joining the planting team."},
    {id:"S4", title:"Budget and accessibility", text:"The fictional project budget is 24,000 rupees. A wheelchair-accessible raised bed and a wide gravel path will be installed near the entrance."}
  ]
};
export const defaultQuestion = "How often do volunteers check the water level?";
const ignored=new Set("a an the what who when where why which how is are was were of on in to does do did for and or with about can could will would me tell many much often every".split(" "));
function words(text){return (text.toLowerCase().match(/[a-z0-9]+/g)||[]).filter(w=>!ignored.has(w));}
export function searchDemo(query) {
  const terms = [...new Set(words(query.slice(0,400)))];
  if (!terms.length) return [];
  return demoDocument.sections.map(section=>{
    const tokens = new Set(words(section.title+" "+section.text));
    return {...section,score:terms.filter(t=>tokens.has(t)).length};
  }).filter(s=>s.score>=Math.min(2,terms.length)).sort((a,b)=>b.score-a.score).slice(0,3);
}
