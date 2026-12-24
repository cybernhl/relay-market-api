export class ApiError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
}
export const badRequest = (m) => new ApiError(400, 'bad_request', m);
export const unauthorized = (m = '缺少或無效的 Authorization') => new ApiError(401, 'unauthorized', m);
export const notFound = (m = '找不到資源') => new ApiError(404, 'not_found', m);
export const conflict = (m) => new ApiError(409, 'conflict', m);
