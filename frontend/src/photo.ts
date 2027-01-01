/** The address of the optional cockpit photograph, or undefined without the file.
    It is not in Git (see .gitignore). A glob that matches nothing is an empty list, while an
    `import` or a CSS url() of a missing file fails or leaves a broken address in the build. */
export const cockpitPhoto = Object.values(import.meta.glob<string>("./assets/cockpit.jpg",
  { eager: true, query: "?url", import: "default" }))[0];
