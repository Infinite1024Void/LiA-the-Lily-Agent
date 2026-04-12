#!/bin/bash
# commands/fsm/common.sh — shared helpers for FSM subcommands
# Loaded by lib/fsm.sh before dispatching to subcommands

_fsm_header() { echo -e "\n${CYAN}── lia fsm ${FSM_CMD} ──${NC}"; }
_ok()  { echo -e "${GREEN}✅${NC} $1"; }
_err() { echo -e "${RED}❌${NC} $1"; }
_wrn() { echo -e "${YELLOW}⚠️ ${NC} $1"; }
