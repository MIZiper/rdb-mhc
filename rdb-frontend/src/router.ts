import { createRouter } from "sv-router";
import { TagAdmin } from "@mizip/tc";
import MainPage from "./pages/MainPage.svelte";
import MySpace from "./pages/MySpace.svelte";
import TagSearchResult from "./pages/TagSearchResult.svelte";
import ResourceDetailPage from "./pages/ResourceDetail.svelte";
import PushDialogSvelte from "./dev/PushDialog.svelte";
import TypeProcPage from "./pages/TypeProcPage.svelte";
import NewTypedResource from "./pages/NewTypedResource.svelte";
import QueryPage from "./pages/QueryPage.svelte";
import AggregatePage from "./pages/AggregatePage.svelte";

export const router = createRouter({
    "/": MainPage,
    "/items/:id": ResourceDetailPage,
    "/dev-test": PushDialogSvelte,
    "/mine": MySpace,
    "/new": NewTypedResource,
    "/query": QueryPage,
    "/aggregate": AggregatePage,
    "/tags": TagAdmin,
    "/tags/:tag_id/:tag_str": TagSearchResult,
    "/types/:type_name": TypeProcPage,
});
