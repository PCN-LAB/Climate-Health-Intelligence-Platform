import type { IncomingMessage, ServerResponse } from 'node:http';

/** Ambient types for the plain-JS mock handler module (handlers.mjs is
 * intentionally dependency-free ESM, not TypeScript). */
export declare function handleApiRequest(req: IncomingMessage, res: ServerResponse): boolean;
