/** Set when the app is built for a public host (VITE_PUBLIC_DEMO=1): nothing can be saved and only the
 *  fictional examples exist. The API enforces both; this only keeps the pages from offering them. */
export const PUBLIC_DEMO = import.meta.env.VITE_PUBLIC_DEMO === "1";
