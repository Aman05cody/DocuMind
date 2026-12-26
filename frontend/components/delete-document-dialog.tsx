"use client";
import {useEffect,useRef} from "react";
import {Button} from "@/components/ui/button";

export function DeleteDocumentDialog({name,onCancel,onConfirm}:{name:string;onCancel:()=>void;onConfirm:()=>void}){
 const dialog=useRef<HTMLDialogElement>(null);
 useEffect(()=>{
  const el=dialog.current;
  if(!el)return;
  const previous=document.activeElement as HTMLElement|null;
  el.showModal();
  return()=>{if(el.open)el.close();previous?.focus()};
 },[]);
 return <dialog ref={dialog} className="delete-dialog" aria-labelledby="delete-document-title" aria-describedby="delete-document-description" onCancel={e=>{e.preventDefault();onCancel()}}>
  <h2 id="delete-document-title">Delete document?</h2>
  <p id="delete-document-description">Deleting <strong>{name}</strong> removes its original file, passages and semantic vectors. All saved conversations and citations in this workspace will be cleared. This cannot be undone.</p>
  <div className="delete-dialog-actions"><Button autoFocus className="secondary" onClick={onCancel}>Cancel</Button><Button className="destructive" onClick={onConfirm}>Delete document</Button></div>
 </dialog>
}
