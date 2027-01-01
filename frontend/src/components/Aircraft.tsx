/** The AeroTutor aircraft from above, flying to the right, on a 24 × 24 grid.
    style.css (slider) and index.html (tab icon) contain the same outline. */
export const AIRCRAFT = "M22.5 12c0-.8-1.4-1.5-3-1.5h-4.9L9.4 3H7.2l2.6 7.5H5.4L3.6 "
  + "8.2H2l1 3.8-1 3.8h1.6l1.8-2.3h4.4L7.2 21h2.2l5.2-7.5h4.9c1.6 0 3-.7 3-1.5z";

export function AircraftIcon() {
  return <svg className="icon solid" viewBox="0 0 24 24" aria-hidden="true"><path d={AIRCRAFT} /></svg>;
}

/** The aircraft at the end of a curved flight path. The name beside it is the text. */
export function AeroTutorLogo() {
  return (
    <svg className="logo" viewBox="0 0 40 28" aria-hidden="true">
      <path className="logo-path" d="M3 25c10 1 19-3 24-11" />
      <circle className="logo-start" cx="3" cy="25" r="1.7" />
      <g className="logo-aircraft">
        <path d={AIRCRAFT} transform="translate(29 10) rotate(-38) scale(.82) translate(-12 -12)" />
      </g>
    </svg>
  );
}
