function createHealthHandler(fetcher, timeout, environment) {
  return async function handler(req,res) {
    res.setHeader("Cache-Control","no-store, private");
    res.setHeader("X-Content-Type-Options","nosniff");
    res.setHeader("X-Robots-Tag","noindex, nofollow");
    if (environment.VERCEL_ENV !== "preview") return res.status(404).json({status:"disabled"});
    if (req.method !== "GET") {
      res.setHeader("Allow","GET");
      return res.status(405).json({status:"method_not_allowed"});
    }
    try {
      const upstream = await fetcher("https://galant.dpdns.org/api/v1/health", {
        method:"GET",headers:{"Accept":"application/json"},credentials:"omit",
        cache:"no-store",redirect:"error",signal:timeout(5000)
      });
      if (!upstream.ok || !/^application\/json(?:\s*;|$)/i.test(upstream.headers.get("content-type") || "")) {
        return res.status(502).json({status:"unavailable"});
      }
      const result=await upstream.json();
      if (result?.status !== "ok" || result?.service !== "galant-post-api") return res.status(502).json({status:"unavailable"});
      return res.status(200).json({status:"ok",service:"galant-post-api",mode:"read-only"});
    } catch {
      return res.status(502).json({status:"unavailable"});
    }
  };
}

export { createHealthHandler };
export default createHealthHandler(globalThis.fetch, ms => AbortSignal.timeout(ms), process.env);
