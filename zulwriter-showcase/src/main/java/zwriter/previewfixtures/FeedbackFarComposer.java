package zwriter.previewfixtures;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zul.Label;

/**
 * Composer for {@code preview-fixtures/feedback-far.zul}: pressing Save shows a confirmation at the
 * top of the page, a screenful away from the button.
 */
public class FeedbackFarComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;

    @Wire
    private Label confirmation;

    @Listen("onClick = #save")
    public void saved() {
        confirmation.setVisible(true);
    }
}
