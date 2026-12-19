import { createRouter } from "sv-router";
import MainPage from "./pages/MainPage.svelte";
import ResourceDetailPage from "./pages/ResourceDetail.svelte";
import NewResource from "./components/NewResource.svelte";
import TagSearchPage from "./pages/TagSearchResult.svelte";
import MySpace from "./pages/MySpace.svelte";
import TagAdmin from "./pages/TagAdmin.svelte";

export const router = createRouter({
    "/": MainPage,
    "/items/:id": ResourceDetailPage,
    "/new": NewResource,
    "/mine": MySpace,
    "/tags": TagAdmin,
    "/tags/:tag_id/:tag_str": TagSearchPage,
});
