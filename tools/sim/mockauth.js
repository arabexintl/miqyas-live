let id = sessionStorage.getItem("muid") || ("A" + Math.random().toString(36).slice(2,10)); sessionStorage.setItem("muid", id);
export const getAuth = () => ({});
export const signInAnonymously = async () => ({ user: { uid: id } });
export const onAuthStateChanged = (a, cb) => { setTimeout(() => cb({ uid: id }), 50); return () => {}; };
