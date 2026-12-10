"""Publish exam grade hashes in ordinary Sepolia transactions."""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from time import monotonic, time
from urllib.request import Request, urlopen

from eth_account import Account
from eth_account.signers.local import LocalAccount

from app.core.config import settings
from app.core.database import SessionLocal
from app.modules.workspace import grade_proofs
from app.modules.workspace.repository import rows

logger = logging.getLogger("queryx.workspace.sepolia")
SEPOLIA_CHAIN_ID = 11155111
RPC_TIMEOUT = 5


class SepoliaRPCError(RuntimeError):
    """An RPC request failed or returned unexpected data."""


class GradeProofPublisher:
    def __init__(self, rpc_url: str, account: LocalAccount, started_at: datetime):
        self.rpc_url = rpc_url
        self.account = account
        self.started_at = started_at
        self.store: tuple[Path, datetime] | None = None
        self.scan_after: tuple[datetime, int] | None = None
        self.next_scan_at = 0.0

    def _rpc(self, method: str, *params):
        request = Request(
            self.rpc_url,
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(
                "utf-8"
            ),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=RPC_TIMEOUT) as response:
            result = json.load(response)
        if not isinstance(result, dict) or "error" in result or "result" not in result:
            raise SepoliaRPCError(method)
        return result["result"]

    def _discover_finished_attempts(self, path: Path, enabled_from: datetime) -> None:
        after_time, after_id = self.scan_after or (enabled_from, 0)
        with SessionLocal() as db:
            attempts = rows(
                db,
                """
                SELECT a.attempt_id, a.total_score, a.end_at
                FROM practice_attempts a JOIN practice_rooms r USING (room_id)
                WHERE r.duration > 0 AND a.status IN ('submitted', 'expired')
                    AND a.total_score IS NOT NULL
                    AND (a.end_at, a.attempt_id) > (:after_time, :after_id)
                ORDER BY a.end_at, a.attempt_id
                LIMIT 100
                """,
                after_time=after_time,
                after_id=after_id,
            )
        grade_proofs.record_attempts(path, attempts)
        # Rescan from the original boundary to recover commits that reached PostgreSQL late.
        if len(attempts) == 100:
            self.scan_after = (attempts[-1]["end_at"], attempts[-1]["attempt_id"])
        else:
            self.scan_after = None
            self.next_scan_at = monotonic() + 15

    def process_one(self) -> bool:
        if self.store is None:
            with SessionLocal() as db:
                self.store = grade_proofs.initialize(db, self.started_at)
        path, enabled_from = self.store
        if monotonic() >= self.next_scan_at:
            try:
                self._discover_finished_attempts(path, enabled_from)
            except Exception as error:
                self.next_scan_at = monotonic() + 15
                logger.warning("Grade proof discovery will be retried: %s", type(error).__name__)

        # The lease expires even if the process stops after it has signed the transaction.
        with grade_proofs.connection(path, write=True) as db:
            selected = db.execute(
                """
                SELECT * FROM exam_grade_proofs
                WHERE status = 'pending' AND next_check_at <= ?
                ORDER BY next_check_at, attempt_id
                LIMIT 1
                """,
                (time(),),
            ).fetchone()
            if selected is not None:
                db.execute(
                    "UPDATE exam_grade_proofs SET next_check_at = ? WHERE attempt_id = ?",
                    (time() + 30, selected["attempt_id"]),
                )
        if selected is None:
            return self.scan_after is not None

        if int(self._rpc("eth_chainId"), 16) != SEPOLIA_CHAIN_ID:
            raise SepoliaRPCError("Sepolia chain ID mismatch")

        proof = dict(selected)
        if proof["transaction_hash"] is None:
            proof = self._sign(path, proof)
        if proof is not None:
            self._publish(path, proof)
        return True

    def _sign(self, path: Path, proof: dict) -> dict | None:
        address = self.account.address
        data = f"0x{proof['grade_hash']}"
        if self._rpc("eth_getCode", address, "latest") != "0x":
            raise SepoliaRPCError("The signing wallet must be a regular account")
        gas_price = int(self._rpc("eth_gasPrice"), 16)
        gas = int(
            self._rpc(
                "eth_estimateGas",
                {
                    "from": address,
                    "to": address,
                    "value": "0x0",
                    "data": data,
                    "gasPrice": hex(gas_price),
                },
            ),
            16,
        )

        pending_nonce = int(self._rpc("eth_getTransactionCount", address, "pending"), 16)
        with grade_proofs.connection(path, write=True) as db:
            current = db.execute(
                "SELECT * FROM exam_grade_proofs WHERE attempt_id = ?",
                (proof["attempt_id"],),
            ).fetchone()
            if current is None or current["status"] != "pending":
                return None
            if current["transaction_hash"] is not None:
                return dict(current)

            reserved_nonce = db.execute(
                """
                    SELECT COALESCE(max(signer_nonce) + 1, 0)
                    FROM exam_grade_proofs WHERE signer_address = :address
                """,
                {"address": address.lower()},
            ).fetchone()[0]
            nonce = max(pending_nonce, reserved_nonce)
            signed = self.account.sign_transaction(
                {
                    "chainId": SEPOLIA_CHAIN_ID,
                    "nonce": nonce,
                    "to": address,
                    "value": 0,
                    "data": data,
                    "gas": gas,
                    "gasPrice": gas_price,
                }
            )
            proof = {
                **dict(current),
                "signer_address": address.lower(),
                "signer_nonce": nonce,
                "transaction_hash": f"0x{bytes(signed.hash).hex()}",
                "signed_transaction": f"0x{bytes(signed.raw_transaction).hex()}",
            }
            db.execute(
                """
                    UPDATE exam_grade_proofs
                    SET signer_address = :signer_address, signer_nonce = :signer_nonce,
                        transaction_hash = :transaction_hash,
                        signed_transaction = :signed_transaction
                    WHERE attempt_id = :attempt_id
                """,
                proof,
            )
        return proof

    @staticmethod
    def _matches_grade_proof(proof: dict, transaction: dict) -> bool:
        return (
            transaction["from"].lower() == proof["signer_address"]
            and (transaction["to"] or "").lower() == proof["signer_address"]
            and int(transaction["value"], 16) == 0
            and transaction["input"].lower() == f"0x{proof['grade_hash']}"
        )

    @staticmethod
    def _save_finalized_proof(path: Path, proof: dict, tx_hash: str, status: str) -> None:
        with grade_proofs.connection(path, write=True) as db:
            db.execute(
                """
                UPDATE exam_grade_proofs
                SET status = :status, transaction_hash = :new_hash,
                    signed_transaction = CASE
                        WHEN transaction_hash = :new_hash THEN signed_transaction ELSE NULL
                    END
                WHERE attempt_id = :attempt_id AND transaction_hash = :old_hash
                    AND status = 'pending'
                """,
                {
                    "attempt_id": proof["attempt_id"],
                    "old_hash": proof["transaction_hash"],
                    "new_hash": tx_hash,
                    "status": status,
                },
            )

    def _recover_consumed_nonce(self, path: Path, proof: dict) -> bool:
        address, nonce = proof["signer_address"], proof["signer_nonce"]
        if int(self._rpc("eth_getTransactionCount", address, "finalized"), 16) <= nonce:
            return False

        # Find the finalized transaction that consumed the nonce before changing the proof.
        head = self._rpc("eth_getBlockByNumber", "finalized", False)
        if head is None:
            return True
        high = int(head["number"], 16)
        distance = 64
        low = max(0, high - distance)
        while low > 0:
            count = int(self._rpc("eth_getTransactionCount", address, hex(low)), 16)
            if count <= nonce:
                break
            high = low
            distance *= 2
            low = max(0, high - distance)
        while high - low > 1:
            middle = (low + high) // 2
            count = int(self._rpc("eth_getTransactionCount", address, hex(middle)), 16)
            if count > nonce:
                high = middle
            else:
                low = middle
        block = self._rpc("eth_getBlockByNumber", hex(high), True)
        if block is None:
            return True
        replacement = next(
            (
                tx
                for tx in block["transactions"]
                if tx["from"].lower() == address and int(tx["nonce"], 16) == nonce
            ),
            None,
        )
        if replacement is None:
            return True
        replacement_hash = replacement["hash"].lower()
        if replacement_hash == proof["transaction_hash"]:
            return True
        if self._matches_grade_proof(proof, replacement):
            receipt = self._rpc("eth_getTransactionReceipt", replacement_hash)
            if (
                receipt is None
                or receipt["blockHash"] != block["hash"]
                or receipt["transactionHash"].lower() != replacement_hash
            ):
                return True
            if receipt["status"] == "0x1":
                self._save_finalized_proof(path, proof, replacement_hash, "confirmed")
                return True

        with grade_proofs.connection(path, write=True) as db:
            db.execute(
                """
                UPDATE exam_grade_proofs
                SET signer_address = NULL, signer_nonce = NULL, transaction_hash = NULL,
                    signed_transaction = NULL, next_check_at = 0
                WHERE attempt_id = :attempt_id AND transaction_hash = :transaction_hash
                    AND status = 'pending'
                """,
                proof,
            )
        return True

    def _publish(self, path: Path, proof: dict) -> None:
        tx_hash = proof["transaction_hash"]
        receipt = self._rpc("eth_getTransactionReceipt", tx_hash)
        if receipt is None:
            if self._recover_consumed_nonce(path, proof):
                return
            if self._rpc("eth_getTransactionByHash", tx_hash) is None:
                sent_hash = self._rpc("eth_sendRawTransaction", proof["signed_transaction"])
                if sent_hash.lower() != tx_hash:
                    raise SepoliaRPCError("Unexpected transaction hash")
            return

        finalized = self._rpc("eth_getBlockByNumber", "finalized", False)
        if finalized is None or int(receipt["blockNumber"], 16) > int(finalized["number"], 16):
            return
        block = self._rpc("eth_getBlockByNumber", receipt["blockNumber"], False)
        if block is None or block["hash"] != receipt["blockHash"]:
            return

        transaction = self._rpc("eth_getTransactionByHash", tx_hash)
        if transaction is None or transaction["blockHash"] != receipt["blockHash"]:
            return
        status = (
            "confirmed"
            if receipt["status"] == "0x1"
            and transaction["hash"].lower() == tx_hash
            and self._matches_grade_proof(proof, transaction)
            else "failed"
        )
        self._save_finalized_proof(path, proof, tx_hash, status)


async def publish_grade_proofs(stop: asyncio.Event, started_at: datetime) -> None:
    try:
        account = Account.from_key(settings.sepolia_private_key.get_secret_value().strip())
    except Exception:
        logger.error("SEPOLIA_PRIVATE_KEY is invalid")
        return

    publisher = GradeProofPublisher(
        settings.sepolia_rpc_url.get_secret_value().strip(), account, started_at
    )
    while not stop.is_set():
        processed = False
        try:
            processed = await asyncio.to_thread(publisher.process_one)
        except Exception as error:
            # An HTTP exception can contain the API key in the RPC URL.
            reason = str(error) if isinstance(error, SepoliaRPCError) else type(error).__name__
            logger.warning("Sepolia grade proof will be retried: %s", reason)

        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5 if processed else 5)
        except TimeoutError:
            pass
