import { createRouter } from "sv-router";
import MainPage from "./pages/MainPage.svelte";
import ClientAdmin from "./pages/ClientAdmin.svelte";
import ClientList from "./pages/ClientList.svelte";
import RegisteredNodes from "./pages/RegisteredNodes.svelte";
import DeepSearchPage from "./pages/DeepSearchPage.svelte";
import TagDetailPage from "./pages/TagDetailPage.svelte";

export const router = createRouter({
    "/": MainPage,
    "/clients": ClientList,
    "/clients/:id": ClientAdmin,
    "/bindings": RegisteredNodes,
    "/tags/:ref": TagDetailPage,
    "/search": DeepSearchPage,
});
