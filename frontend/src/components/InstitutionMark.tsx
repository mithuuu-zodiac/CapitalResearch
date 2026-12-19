import { useState } from "react";
import type { CSSProperties } from "react";
const BANKS: Record<string, { domain: string; short: string; tone: string }> = {
  KOTAKBANK:{domain:"kotak.com",short:"K",tone:"#ed1c24"}, ICICIBANK:{domain:"icicibank.com",short:"i",tone:"#b51f2b"},
  HDFCBANK:{domain:"hdfcbank.com",short:"H",tone:"#004c8f"}, AXISBANK:{domain:"axisbank.com",short:"A",tone:"#97144d"},
  SBIN:{domain:"sbi.co.in",short:"S",tone:"#2874b8"}, PNB:{domain:"pnbindia.in",short:"P",tone:"#8b1d2c"},
  BANKBARODA:{domain:"bankofbaroda.in",short:"B",tone:"#ed6c24"}, INDUSINDBK:{domain:"indusind.com",short:"I",tone:"#a51d36"},
  IDFCFIRSTB:{domain:"idfcfirstbank.com",short:"F",tone:"#9a1f36"}, BANDHANBNK:{domain:"bandhanbank.com",short:"B",tone:"#d71920"}
};
interface InstitutionMarkProps { ticker:string; name:string; size?:"sm"|"md"; }
export function InstitutionMark({ticker,name,size="md"}:InstitutionMarkProps) {
 const key=ticker.toUpperCase().replace(/\.NS$|\.BO$/g,"").replace(/[^A-Z0-9]/g,"");
 const bank=BANKS[key]; const [failed,setFailed]=useState(false);
 return <span className={`institution-mark institution-mark--${size}`} title={name}>
  {bank&&!failed ? <img src={`https://logo.clearbit.com/${bank.domain}`} alt={`${name} logo`} loading="lazy" onError={()=>setFailed(true)} />
   : <span className="institution-monogram" style={{"--mark-tone":bank?.tone??"var(--color-cool)"} as CSSProperties}>{bank?.short??key.slice(0,1)??"?"}</span>}
 </span>;
}