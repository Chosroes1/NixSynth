path:
let expression = import (builtins.toPath path);
in if builtins.isFunction expression then expression { lib = import ./compose.nix; }
   else expression
