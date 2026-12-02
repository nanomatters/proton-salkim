# About Proton Wineland and Salkim

## Which name do I use?

Both are valid right now. People often confuse Wineland with Wayland. Knowing
that Wineland originated from Proton-CachyOS, some report Wayland issues to
the CachyOS team even though they are using Wineland. I have also seen websites
refer to Wayland as Wineland when discussing other Proton distributions, such
as CachyOS or GE, that use Wayland work from Wineland/Salkim.

The project started with Wayland improvements in Wine but has grown far beyond
that. Salkim means "bunch" in Turkish, as in "a bunch of grapes". That seems
to be a more suitable name. Some people prefer Wineland because they think it
sounds better. :)

For now, I haven't made a complete switch. I use the Salkim suffix for each
modified component. The Proton distribution is still called Wineland, while I
use Salkim for the project as a whole.

## What is the relationship to CachyOS Proton?

Proton Wineland grew from CachyOS Proton and retains its build, integration
and runtime foundations. Development now spans independently maintained Wine,
DXVK, VKD3D-Proton and Mesa branches, as well as changes to the Proton runtime
and build itself.

Early on, Proton Wineland was regularly rebased onto the latest CachyOS
branches. As its Wayland work expanded, rebasing the Wine component became
increasingly difficult. Repeatedly resolving the growing number of conflicts
began to destabilise the codebase, so Proton Wineland now maintains its Wine
work independently and selectively picks compatible upstream and bleeding edge
changes.

An early possibility was contributing the Wineland changes directly to
CachyOS. As the project grew in scope and followed its own technical
direction, independent development became the better fit. This gives Proton
Wineland room to pursue broader solutions when they can improve the Proton
experience.

CachyOS has its own development priorities and established relationships with
the Wine development process. I have great respect for the CachyOS maintainers
and developers and value their tremendous work.

## Is it experimental?

Yes. I want environment variables, command line parameters and workarounds
for individual titles to be the exception. Where possible, the aim is to find
the underlying problem and fix it where it occurs. Sometimes that means
working on more than one component.

I test improvements in the games and applications that exposed them. Some
games may even run more reliably as a result. How much a change helps
elsewhere depends on the application and system. New changes can also
introduce bugs.

## How is artificial intelligence used?

AI tools are a regular part of Proton Wineland's development process. I use
them to analyse logs, investigate problems, review changes and help fix or
generate code when I consider that appropriate.

Before delivery, every commit goes through a review assisted by AI. I examine
the findings and decide whether the suggested changes are technically sound
and suitable for the project. When they are, I may let the AI modify the code
and then review the result again. I remain responsible for the engineering
judgement, testing and code that is delivered. Used thoughtfully, these tools
can speed up an investigation and help spot things I might otherwise miss.
