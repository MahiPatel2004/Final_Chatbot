import React from "react";
import { AppBar, Toolbar, Typography, Button } from "@mui/material";

export default function Navbar() {
  const logout = () => {
    localStorage.removeItem("token");
    window.location.href = "/login";
  };

  return (
    <AppBar position="static">
      <Toolbar>
        <Typography variant="h6" sx={{ flexGrow: 1 }}>
          OmniVillage Admin
        </Typography>

        <Button color="inherit" onClick={() => window.location.href="/upload"}>
          Upload
        </Button>

        <Button color="inherit" onClick={() => window.location.href="/chat"}>
          Chat
        </Button>

        <Button color="inherit" onClick={logout}>
          Logout
        </Button>
      </Toolbar>
    </AppBar>
  );
}
