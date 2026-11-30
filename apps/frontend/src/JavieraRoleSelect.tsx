import {useEffect, useId, useRef, useState} from "react";
import {ChevronDown} from "lucide-react";

type Props = {
  value:string;
  options:string[];
  onChange:(value:string)=>void;
  disabled?:boolean;
};

function normalize(value:string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("es");
}

export default function JavieraRoleSelect({value, options, onChange, disabled=false}:Props) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [above, setAbove] = useState(false);
  const [height, setHeight] = useState(220);
  const choices = [...new Set(["TECHUMBRE", ...options])]
    .filter(item=>normalize(item).includes(normalize(query.trim())));

  useEffect(()=>{setActive(0);}, [query]);
  useEffect(()=>{if (!open) setQuery("");}, [open]);
  useEffect(()=>{
    if (!open) return;
    function position() {
      const bounds = root.current?.getBoundingClientRect();
      if (!bounds) return;
      const visibleTop = window.visualViewport?.offsetTop || 0;
      const below = visibleTop + (window.visualViewport?.height || window.innerHeight) - bounds.bottom - 12;
      const headerBottom = document.querySelector(".topbar")?.getBoundingClientRect().bottom || 0;
      const aboveSpace = bounds.top - Math.max(visibleTop, headerBottom) - 12;
      const placeAbove = below < 220 && aboveSpace > below;
      setAbove(placeAbove);
      setHeight(Math.max(40, Math.min(220, placeAbove ? aboveSpace : below)));
    }
    function outside(event:PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    position();
    window.visualViewport?.addEventListener("resize", position);
    window.visualViewport?.addEventListener("scroll", position);
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    document.addEventListener("pointerdown", outside);
    return ()=>{
      window.visualViewport?.removeEventListener("resize", position);
      window.visualViewport?.removeEventListener("scroll", position);
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
      document.removeEventListener("pointerdown", outside);
    };
  }, [open]);
  useEffect(()=>{
    if (open) root.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({block:"nearest"});
  }, [active, open]);

  function choose(option:string) {
    root.current?.querySelector("input")?.focus();
    onChange(option);
    setOpen(false);
  }

  return <div ref={root} className="jv-role-select">
    <div className="jv-role-input">
      <input aria-label="Cargo o especialidad" role="combobox" aria-autocomplete="list" aria-expanded={open}
        aria-controls={id} aria-activedescendant={open && choices.length ? `${id}-${active}` : undefined}
        value={value} disabled={disabled} autoComplete="off" placeholder="Buscar cargo o especialidad"
        onFocus={()=>{setQuery("");setOpen(true);}}
        onChange={event=>{setQuery(event.target.value);onChange(event.target.value);setOpen(true);}}
        onKeyDown={event=>{
          if (event.key === "Escape") setOpen(false);
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
            const direction = event.key === "ArrowDown" ? 1 : -1;
            if (open) setActive(index=>Math.max(0, Math.min(choices.length-1, index+direction)));
            else setActive(direction === 1 ? 0 : Math.max(0, choices.length-1));
          }
          if (event.key === "Enter" && open) {
            event.preventDefault();
            if (choices[active]) choose(choices[active]);
          }
          if (event.key === "Tab") setOpen(false);
        }}/>
      <button type="button" aria-label="Mostrar cargos" disabled={disabled} tabIndex={-1} onClick={()=>{
        const next = !open;
        if (next) setQuery("");
        root.current?.querySelector("input")?.focus();
        setOpen(next);
      }}><ChevronDown size={17}/></button>
    </div>
    {open && <div className={"jv-role-options"+(above ? " above" : "")} style={{maxHeight:height}}
      id={id} role="listbox" aria-label="Cargos disponibles">
      {choices.map((option,index)=><div key={option} id={`${id}-${index}`} role="option" aria-selected={active === index}
        onMouseDown={event=>event.preventDefault()} onMouseMove={()=>setActive(index)} onClick={()=>choose(option)}>{option}</div>)}
      {!choices.length && <p role="status">Sin coincidencias. Revisa el nombre del cargo.</p>}
    </div>}
  </div>;
}
