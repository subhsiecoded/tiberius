export async function resolve(specifier, context, next) {
    if (specifier === "server-only")
        return { url: "data:text/javascript,export {}", shortCircuit: true };
    if (specifier === "next/headers")
        return next("next/headers.js", context);
    return next(specifier, context);
}
