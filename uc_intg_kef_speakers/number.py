"""KEF speaker number entities (DSP values as sliders, Remote firmware 2.14.0+)."""

import logging
from typing import Any

from ucapi import StatusCodes, number
from ucapi_framework import NumberEntity

from uc_intg_kef_speakers.config import KEFConfig
from uc_intg_kef_speakers.const import DSP_NAMES, DSP_OPTION_MAPPING, DSP_UNITS
from uc_intg_kef_speakers.device import KEFDevice

_LOG = logging.getLogger(__name__)


class KEFNumber(NumberEntity):
    """One DSP value; the speaker only accepts the discrete steps of its table."""

    def __init__(self, device_config: KEFConfig, device: KEFDevice, which: str) -> None:
        self._device = device
        self._which = which
        self._steps: list[float | int] = list(DSP_OPTION_MAPPING[which])
        step = self._steps[1] - self._steps[0]
        super().__init__(
            f"number.{device_config.identifier}.{which}",
            f"{device_config.name} {DSP_NAMES[which]}",
            [],
            {number.Attributes.STATE: number.States.UNKNOWN, number.Attributes.VALUE: None},
            options={
                number.Options.MIN: self._steps[0],
                number.Options.MAX: self._steps[-1],
                number.Options.STEP: step,
                number.Options.DECIMALS: 1 if isinstance(step, float) and step % 1 else 0,
                number.Options.UNIT: DSP_UNITS[which],
                number.Options.DISPLAY_MODE: number.DisplayMode.SLIDER,
            },
            cmd_handler=self._handle_command,
        )
        self.subscribe_to_device(device)

    def _nearest(self, target: float) -> float | int:
        return min(self._steps, key=lambda step: abs(step - target))

    async def sync_state(self) -> None:
        if not self._device.available:
            self.update({number.Attributes.STATE: number.States.UNAVAILABLE})
            return
        self.update(
            {
                number.Attributes.STATE: number.States.ON,
                number.Attributes.VALUE: self._device.dsp.get(self._which),
            }
        )

    async def _handle_command(self, entity: Any, cmd_id: str, params: dict | None = None, *_a: Any) -> StatusCodes:
        params = params or {}
        current = self._device.dsp.get(self._which)
        step = params.get("step") or self.options[number.Options.STEP]
        try:
            match cmd_id:
                case number.Commands.SET_VALUE if "value" in params:
                    target = float(params["value"])
                case number.Commands.INCREMENT:
                    target = (current if current is not None else self._steps[0]) + step
                case number.Commands.DECREMENT:
                    target = (current if current is not None else self._steps[0]) - step
                case _:
                    return StatusCodes.NOT_IMPLEMENTED
            await self._device.set_dsp(self._which, self._nearest(target))
            return StatusCodes.OK
        except (TypeError, ValueError):
            return StatusCodes.BAD_REQUEST
        except Exception as err:  # pylint: disable=broad-exception-caught
            _LOG.error("[%s] Number command error (%s): %s", entity.id, cmd_id, err)
            return StatusCodes.SERVER_ERROR


def create_numbers(device_config: KEFConfig, device: KEFDevice) -> list[NumberEntity]:
    return [KEFNumber(device_config, device, which) for which in DSP_OPTION_MAPPING]
