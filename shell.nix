let
  unstable = import (fetchTarball "https://nixos.org/channels/nixos-unstable/nixexprs.tar.xz") { };
in { pkgs ? import <nixpkgs> { }, }:
with unstable;

mkShell {
  buildInputs = [
    (python3.withPackages (ps: with ps; [
      monarchmoneycommunity
      requests
      python-dotenv
    ]))
  ];
}
