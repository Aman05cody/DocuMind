"use client";
import {Moon, Sun} from "lucide-react";
import {toggleTheme} from "@/lib/theme.mjs";
export function ThemeToggle() {
  return <button type="button" className="theme-toggle" aria-label="Switch light or dark theme" onClick={()=>{
    try { toggleTheme(document.documentElement,localStorage); }
    catch { toggleTheme(document.documentElement,null); }
  }}><Sun className="theme-sun" size={20}/><Moon className="theme-moon" size={20}/></button>;
}
