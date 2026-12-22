<script lang="ts">
  import {
    Dropdown,
    DropdownItem,
    DropdownMenu,
    DropdownToggle,
    Nav,
    Navbar,
    NavbarBrand,
    NavItem,
    NavLink,
    Styles,
  } from "@sveltestrap/sveltestrap";

  import { Router } from "sv-router";
  import { setContext, onMount } from "svelte";
  import {
    checkAuth,
    fetchAppConfig,
    login,
    logout,
    setAuthContext,
    setDevAuth,
    type KeycloakConfig,
    type AuthState,
  } from "@mizip/tc";
  import { router } from "./router";

  setContext("router", router);

  let auth: AuthState = $state({
    authenticated: false,
    user: null,
    token: null,
    roles: [],
  });
  setAuthContext(() => auth);
  let kcConfig: KeycloakConfig | null = $state(null);

  onMount(async () => {
    const config = await fetchAppConfig();
    if (config.auth_disabled) {
      const state: AuthState = {
        authenticated: true,
        user: {
          sub: config.user_sub || "dev",
          name: config.user_name || "Developer",
        },
        token: null,
        roles: config.user_roles ?? [],
      };
      setDevAuth(state);
      auth = state;
      return;
    }
    const keycloakConfig: KeycloakConfig = {
      url: config.kc_url ?? "",
      realm: config.kc_realm ?? "",
      clientId: config.kc_client_id ?? "",
    };
    kcConfig = keycloakConfig;
    auth = await checkAuth(keycloakConfig);
  });

  async function doLogin() { if (kcConfig) await login(kcConfig); }
  async function doLogout() { if (kcConfig) await logout(kcConfig); }
</script>

<Styles />

<main>
  <Navbar color="primary" theme="dark">
    <NavbarBrand class="link-light">
      <img src="/tc-logo.png" alt="RDB logo" height="36px" />
      Resource database
    </NavbarBrand>
    <Nav>
      <NavItem>
        <NavLink class="link-light" href="/new">New</NavLink>
      </NavItem>
      <NavItem>
        <NavLink class="link-light" href="/tags">Tags</NavLink>
      </NavItem>
      <Dropdown nav>
        <DropdownToggle nav caret class="link-light">Advanced Search</DropdownToggle>
        <DropdownMenu>
          <DropdownItem href="/query">Cross-type Query</DropdownItem>
          <DropdownItem href="/aggregate">Cross-type Aggregate</DropdownItem>
        </DropdownMenu>
      </Dropdown>
      {#if auth.authenticated}
        <Dropdown nav>
          <DropdownToggle nav caret class="text-warning">{auth.user?.name || auth.user?.sub}</DropdownToggle>
          <DropdownMenu end>
            <DropdownItem href="/mine">My Workspace</DropdownItem>
          </DropdownMenu>
        </Dropdown>
        <NavItem>
          <NavLink class="link-light" onclick={doLogout}>Logout</NavLink>
        </NavItem>
      {:else}
        <NavItem>
          <NavLink class="link-light" onclick={doLogin}>Login</NavLink>
        </NavItem>
      {/if}
    </Nav>
  </Navbar>

  <Router />
</main>
