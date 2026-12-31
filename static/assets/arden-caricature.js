// © 2026 Zachary Scott Nelson (O.G. Interwebs) / ANTE, MIT
export const ARDEN_STATES=["idle","thinking","speaking","pleased","alert","overseer","sleeping"];
export function setArdenState(el,state){if(!ARDEN_STATES.includes(state))throw new Error(`unknown Arden state: ${state}`);el.dataset.state=state;el.dataset.label=state==="overseer"?"The Overseer":state;return state;}
