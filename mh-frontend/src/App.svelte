<script lang="ts">
    import { onMount } from "svelte";
    import { setContext } from "svelte";
    import {
        Button,
        Card,
        CardBody,
        Container,
        Nav,
        Navbar,
        NavbarBrand,
        NavItem,
        NavLink,
        Spinner,
        Styles,
    } from "@sveltestrap/sveltestrap";
    import { Router } from "sv-router";

    import { auth, initAuth, login, logout } from "./lib/auth.svelte";
    import { router } from "./router";

    setContext("router", router);

    onMount(() => {
        initAuth();
    });

    const needsLogin = $derived(
        auth.ready &&
            auth.authConfigured &&
            !auth.authDisabled &&
            !auth.authenticated,
    );
</script>

<Styles />

<Navbar color="light" light expand="md" class="border-bottom">
    <Container fluid class="px-3">
        <NavbarBrand href="/">
            <img src="/mh-logo.png" alt="MetaHub logo" height="32px" />
            <span class="ms-2">MetaHub</span>
        </NavbarBrand>

        {#if auth.ready && !needsLogin}
            <Nav navbar class="me-auto">
                <NavItem>
                    <NavLink href="/clients">Clients</NavLink>
                </NavItem>
                <NavItem>
                    <NavLink href="/bindings">Bindings</NavLink>
                </NavItem>
                <NavItem>
                    <NavLink href="/search">Relations</NavLink>
                </NavItem>
            </Nav>
        {/if}

        {#if auth.ready}
            <div class="d-flex align-items-center gap-2">
                {#if auth.authenticated && auth.user}
                    <span class="small text-muted">
                        {auth.user.name}
                    </span>
                    {#if auth.canAdmin}
                        <span class="badge text-bg-danger">admin</span>
                    {:else if auth.canEdit}
                        <span class="badge text-bg-primary">editor</span>
                    {:else}
                        <span class="badge text-bg-secondary">read only</span>
                    {/if}
                    {#if !auth.authDisabled && auth.authConfigured}
                        <Button size="sm" color="secondary" onclick={logout}>
                            Logout
                        </Button>
                    {/if}
                {:else if auth.authConfigured && !auth.authDisabled}
                    <Button size="sm" color="primary" onclick={login}>
                        Login
                    </Button>
                {/if}
            </div>
        {/if}
    </Container>
</Navbar>

<main>
    {#if !auth.ready}
        <div class="text-center py-5">
            <Spinner />
        </div>
    {:else if needsLogin}
        <Container class="py-5" style="max-width: 32rem;">
            <Card>
                <CardBody class="text-center">
                    <h4>MetaHub</h4>
                    <p class="text-muted">
                        Sign in with your organization account to manage tags
                        and search bound data.
                    </p>
                    <Button color="primary" onclick={login}>Login</Button>
                </CardBody>
            </Card>
        </Container>
    {:else}
        {#if auth.error}
            <Container class="pt-3">
                <div class="alert alert-warning">{auth.error}</div>
            </Container>
        {/if}
        <Router />
    {/if}
</main>
