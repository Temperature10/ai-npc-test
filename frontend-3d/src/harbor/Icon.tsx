const paths = {
  display: "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M12 17v4 M8 21h8 M6 13l4-4 3 3 2-2 3 3",
  sail: "M3 17h18l-3 4H6z M11 3 4 14h7z M14 6l6 8h-6z",
  bag: "M4 8h16l1 13H3z M8 10V7a4 4 0 018 0v3",
  talk: "M4 17a9 9 0 113 3L3 21z M8 11h8 M8 14h5",
  map: "M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16",
  log: "M5 3h15v18H5z M3 7h4 M3 12h4 M3 17h4 M11 8h5 M11 12h4",
  compass: "M12 2a10 10 0 110 20 10 10 0 010-20 M16 8l-2.7 5.3L8 16l2.7-5.3z",
  send: "M3 4l18 8-18 8 3-8z M6 12h14",
  home: "M3 10l9-7 9 7 M5 9v12h14V9 M10 21v-7h4v7",
  bell: "M3 6h18v13H3z M3 6l9 8 9-8",
  pin: "M19 10c0 5-7 12-7 12s-7-7-7-12a7 7 0 1114 0 M12 7a3 3 0 100 6 3 3 0 000-6",
  close: "M5 5l14 14 M5 19 19 5",
  arrow: "M4 12h16 M14 6l6 6-6 6",
  people: "M9 3a4 4 0 110 8 4 4 0 010-8 M2 21a7 7 0 0114 0 M16 4a4 4 0 010 7 M18 15q4 1 4 6",
  wave: "M2 8q3-4 6 0t6 0t8 0 M2 14q3-4 6 0t6 0t8 0",
  sun: "M12 7a5 5 0 110 10 5 5 0 010-10 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5 19 19 M19 5l-1.5 1.5 M5 19l1.5-1.5",
  lab: "M9 3h6 M10 3v7L3 20q0 1 2 1h14q2 0 2-1l-7-10V3 M7 15h10"
};
export function Icon({name, size=20}: {name: keyof typeof paths, size?: number}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>;
}
